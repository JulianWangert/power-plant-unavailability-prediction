-- geo.manual_power_plant_location_matches
-- Canonical manual-location import contract; incompatible relations fail closed.

BEGIN;

CREATE SCHEMA IF NOT EXISTS geo;

CREATE TABLE IF NOT EXISTS geo.manual_power_plant_location_matches (
    "Resource EIC" text NOT NULL,
    "Kraftwerk Name" text,
    "Ort" text,
    "Breitengrad (Lat)" numeric,
    "Längengrad (Long)" numeric,
    source_url_1 text,
    source_url_2 text,
    CONSTRAINT pk_geo_manual_power_plant_location_matches
        PRIMARY KEY ("Resource EIC")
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
    WHERE relation_schema.nspname = 'geo'
      AND relation.relname = 'manual_power_plant_location_matches';

    IF actual_relation_kind IS DISTINCT FROM 'r'::"char" THEN
        RAISE EXCEPTION
            'geo.manual_power_plant_location_matches must be an ordinary table, found relkind %.',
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
    WHERE attribute.attrelid =
            'geo.manual_power_plant_location_matches'::regclass
      AND attribute.attnum > 0
      AND NOT attribute.attisdropped;

    IF actual_columns IS DISTINCT FROM ARRAY[
        'Resource EIC:text:NO',
        'Kraftwerk Name:text:YES',
        'Ort:text:YES',
        'Breitengrad (Lat):numeric:YES',
        'Längengrad (Long):numeric:YES',
        'source_url_1:text:YES',
        'source_url_2:text:YES'
    ]::text[] THEN
        RAISE EXCEPTION
            'geo.manual_power_plant_location_matches column contract mismatch: %',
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
            'geo.manual_power_plant_location_matches'::regclass
      AND constraint_record.contype = 'p';

    IF actual_primary_key IS DISTINCT FROM ARRAY['Resource EIC']::text[] THEN
        RAISE EXCEPTION
            'geo.manual_power_plant_location_matches primary-key contract mismatch: %',
            actual_primary_key;
    END IF;
END
$contract$;

COMMENT ON TABLE geo.manual_power_plant_location_matches IS
    'Manual web research mapping power-plant coordinates to resource EIC values, including recorded verification URLs.';
COMMENT ON COLUMN geo.manual_power_plant_location_matches.source_url_1 IS
    'First URL recorded while verifying the manually assigned power-plant location.';
COMMENT ON COLUMN geo.manual_power_plant_location_matches.source_url_2 IS
    'Second URL recorded while verifying the manually assigned power-plant location.';

COMMIT;
