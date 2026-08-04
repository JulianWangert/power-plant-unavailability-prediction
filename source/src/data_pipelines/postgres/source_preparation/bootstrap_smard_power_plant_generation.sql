-- smard.power_plant_generation
-- Canonical, idempotent raw-table bootstrap; incompatible relations fail closed.

BEGIN;

CREATE SCHEMA IF NOT EXISTS smard;

CREATE TABLE IF NOT EXISTS smard.power_plant_generation (
    "Timestamp" timestamp with time zone NOT NULL,
    "Kraftwerk" text NOT NULL,
    "Block" text NOT NULL,
    "Leistung_MW" double precision,
    CONSTRAINT pk_smard_power_plant_generation
        PRIMARY KEY ("Timestamp", "Kraftwerk", "Block")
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
    WHERE relation_schema.nspname = 'smard'
      AND relation.relname = 'power_plant_generation';

    IF actual_relation_kind IS DISTINCT FROM 'r'::"char" THEN
        RAISE EXCEPTION
            'smard.power_plant_generation must be an ordinary table, found relkind %.',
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
    WHERE attribute.attrelid = 'smard.power_plant_generation'::regclass
      AND attribute.attnum > 0
      AND NOT attribute.attisdropped;

    IF actual_columns IS DISTINCT FROM ARRAY[
        'Timestamp:timestamp with time zone:NO',
        'Kraftwerk:text:NO',
        'Block:text:NO',
        'Leistung_MW:double precision:YES'
    ]::text[] THEN
        RAISE EXCEPTION
            'smard.power_plant_generation column contract mismatch: %',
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
    WHERE constraint_record.conrelid = 'smard.power_plant_generation'::regclass
      AND constraint_record.contype = 'p';

    IF actual_primary_key IS DISTINCT FROM
            ARRAY['Timestamp', 'Kraftwerk', 'Block']::text[] THEN
        RAISE EXCEPTION
            'smard.power_plant_generation primary-key contract mismatch: %',
            actual_primary_key;
    END IF;
END
$contract$;

CREATE INDEX IF NOT EXISTS power_plant_generation_kraftwerk_timestamp_idx
    ON smard.power_plant_generation ("Kraftwerk", "Timestamp");

DO $index_contract$
DECLARE
    actual_index_columns text[];
    actual_table_oid oid;
    actual_access_method name;
    actual_is_unique boolean;
    actual_is_valid boolean;
    actual_is_ready boolean;
    actual_has_predicate boolean;
    actual_has_expression boolean;
BEGIN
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
    WHERE index_definition.indexrelid =
              'smard.power_plant_generation_kraftwerk_timestamp_idx'::regclass;

    IF actual_index_columns IS DISTINCT FROM
            ARRAY['Kraftwerk', 'Timestamp']::text[]
       OR actual_table_oid IS DISTINCT FROM
            'smard.power_plant_generation'::regclass::oid
       OR actual_access_method IS DISTINCT FROM 'btree'::name
       OR actual_is_unique IS DISTINCT FROM false
       OR actual_is_valid IS DISTINCT FROM true
       OR actual_is_ready IS DISTINCT FROM true
       OR actual_has_predicate IS DISTINCT FROM false
       OR actual_has_expression IS DISTINCT FROM false THEN
        RAISE EXCEPTION
            'smard.power_plant_generation import index contract mismatch: columns=%, table_oid=%, method=%, unique=%, valid=%, ready=%, predicate=%, expression=%',
            actual_index_columns,
            actual_table_oid,
            actual_access_method,
            actual_is_unique,
            actual_is_valid,
            actual_is_ready,
            actual_has_predicate,
            actual_has_expression;
    END IF;
END
$index_contract$;

COMMENT ON TABLE smard.power_plant_generation IS
    'SMARD generation data by power plant and block.';
COMMENT ON COLUMN smard.power_plant_generation."Timestamp" IS
    'Absolute UTC instant parsed from SMARD Europe/Berlin wall time; both DST fallback occurrences are retained.';
COMMENT ON COLUMN smard.power_plant_generation."Kraftwerk" IS
    'Power-plant label retained from the SMARD source archive.';
COMMENT ON COLUMN smard.power_plant_generation."Block" IS
    'Generation-unit or block label retained from the SMARD source archive.';
COMMENT ON COLUMN smard.power_plant_generation."Leistung_MW" IS
    'Reported generation in MW; the current importer writes only finite, non-null measurements.';

COMMIT;
