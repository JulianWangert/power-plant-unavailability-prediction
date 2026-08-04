-- pegel_online.water_level_history
-- Canonical current-contract bootstrap; incompatible existing relations fail closed.

BEGIN;

CREATE SCHEMA IF NOT EXISTS pegel_online;

CREATE TABLE IF NOT EXISTS pegel_online.water_level_history (
    "timestamp" timestamp with time zone NOT NULL,
    pegel_nr character varying(50) NOT NULL,
    value numeric,
    CONSTRAINT water_level_history_pkey PRIMARY KEY (pegel_nr, "timestamp")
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
    JOIN pg_namespace AS schema_record
      ON schema_record.oid = relation.relnamespace
    WHERE schema_record.nspname = 'pegel_online'
      AND relation.relname = 'water_level_history';

    IF actual_relation_kind IS DISTINCT FROM 'r'::"char" THEN
        RAISE EXCEPTION
            'pegel_online.water_level_history must be a regular table; relation kind: %',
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
    WHERE attribute.attrelid = 'pegel_online.water_level_history'::regclass
      AND attribute.attnum > 0
      AND NOT attribute.attisdropped;

    IF actual_columns IS DISTINCT FROM ARRAY[
        'timestamp:timestamp with time zone:NO',
        'pegel_nr:character varying(50):NO',
        'value:numeric:YES'
    ]::text[] THEN
        RAISE EXCEPTION
            'pegel_online.water_level_history column contract mismatch: %',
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
    WHERE constraint_record.conrelid =
            'pegel_online.water_level_history'::regclass
      AND constraint_record.contype = 'p';

    IF actual_primary_key IS DISTINCT FROM ARRAY['pegel_nr', 'timestamp']::text[] THEN
        RAISE EXCEPTION
            'pegel_online.water_level_history primary-key contract mismatch: %',
            actual_primary_key;
    END IF;
END
$contract$;

COMMENT ON TABLE pegel_online.water_level_history IS
    'Validated PegelOnline water-level (W) quarter-hour projection by station and UTC timestamp.';
COMMENT ON COLUMN pegel_online.water_level_history."timestamp" IS
    'UTC quarter-hour timestamp; source timestamps up to one second late are canonicalized backward.';
COMMENT ON COLUMN pegel_online.water_level_history.pegel_nr IS
    'Station number validated against zeitreiheninformation.txt before import.';
COMMENT ON COLUMN pegel_online.water_level_history.value IS
    'Water-level value retained in the archive-declared supported source unit.';

COMMIT;
