-- pegel_online.stations
-- Canonical PegelOnline station-table bootstrap; incompatible relations fail closed.

BEGIN;

CREATE SCHEMA IF NOT EXISTS pegel_online;

CREATE TABLE IF NOT EXISTS pegel_online.stations (
    uuid uuid NOT NULL,
    number character varying(50),
    shortname text,
    longname text,
    km numeric,
    agency text,
    longitude numeric,
    latitude numeric,
    water_shortname text,
    water_longname text,
    valid_from timestamp with time zone NOT NULL,
    valid_to timestamp with time zone,
    CONSTRAINT pk_pegel_online_stations PRIMARY KEY (uuid, valid_from)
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
    WHERE relation_schema.nspname = 'pegel_online'
      AND relation.relname = 'stations';

    IF actual_relation_kind IS DISTINCT FROM 'r'::"char" THEN
        RAISE EXCEPTION
            'pegel_online.stations must be an ordinary table, found relkind %.',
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
    WHERE attribute.attrelid = 'pegel_online.stations'::regclass
      AND attribute.attnum > 0
      AND NOT attribute.attisdropped;

    IF actual_columns IS DISTINCT FROM ARRAY[
        'uuid:uuid:NO',
        'number:character varying(50):YES',
        'shortname:text:YES',
        'longname:text:YES',
        'km:numeric:YES',
        'agency:text:YES',
        'longitude:numeric:YES',
        'latitude:numeric:YES',
        'water_shortname:text:YES',
        'water_longname:text:YES',
        'valid_from:timestamp with time zone:NO',
        'valid_to:timestamp with time zone:YES'
    ]::text[] THEN
        RAISE EXCEPTION
            'pegel_online.stations column contract mismatch: %',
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
    WHERE constraint_record.conrelid = 'pegel_online.stations'::regclass
      AND constraint_record.contype = 'p';

    IF actual_primary_key IS DISTINCT FROM
            ARRAY['uuid', 'valid_from']::text[] THEN
        RAISE EXCEPTION
            'pegel_online.stations primary-key contract mismatch: %',
            actual_primary_key;
    END IF;
END
$contract$;

COMMENT ON TABLE pegel_online.stations IS
    'Versioned master data for PegelOnline measurement stations.';

COMMIT;
