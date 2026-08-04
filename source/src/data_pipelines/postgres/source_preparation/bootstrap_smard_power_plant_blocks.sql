-- smard.power_plant_blocks
-- Create the empty current materialization; incompatible objects fail closed.

BEGIN;

DO $dependency$
DECLARE
    actual_relation_kind "char";
BEGIN
    SELECT relation.relkind
    INTO actual_relation_kind
    FROM pg_class AS relation
    WHERE relation.oid = to_regclass('smard.power_plant_generation');

    IF actual_relation_kind IS DISTINCT FROM 'r'::"char" THEN
        RAISE EXCEPTION
            'smard.power_plant_generation must be an ordinary table before smard.power_plant_blocks is bootstrapped, found relkind %.',
            actual_relation_kind;
    END IF;
END
$dependency$;

CREATE MATERIALIZED VIEW IF NOT EXISTS smard.power_plant_blocks AS
SELECT DISTINCT
    "Kraftwerk",
    "Block"
FROM smard.power_plant_generation
WITH NO DATA;

DO $contract$
DECLARE
    actual_relation_kind "char";
    actual_columns text[];
BEGIN
    SELECT relation.relkind
    INTO actual_relation_kind
    FROM pg_class AS relation
    JOIN pg_namespace AS relation_schema
      ON relation_schema.oid = relation.relnamespace
    WHERE relation_schema.nspname = 'smard'
      AND relation.relname = 'power_plant_blocks';

    IF actual_relation_kind IS DISTINCT FROM 'm'::"char" THEN
        RAISE EXCEPTION
            'smard.power_plant_blocks must be a materialized view, found relkind %.',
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
    WHERE attribute.attrelid = 'smard.power_plant_blocks'::regclass
      AND attribute.attnum > 0
      AND NOT attribute.attisdropped;

    IF actual_columns IS DISTINCT FROM ARRAY[
        'Kraftwerk:text:YES',
        'Block:text:YES'
    ]::text[] THEN
        RAISE EXCEPTION
            'smard.power_plant_blocks column contract mismatch: %',
            actual_columns;
    END IF;

    IF regexp_replace(
        lower(pg_get_viewdef('smard.power_plant_blocks'::regclass, true)),
        '[[:space:]();]',
        '',
        'g'
    ) IS DISTINCT FROM regexp_replace(
        lower(
            'SELECT DISTINCT "Kraftwerk",
                "Block"
             FROM smard.power_plant_generation'
        ),
        '[[:space:]();]',
        '',
        'g'
    ) THEN
        RAISE EXCEPTION
            'smard.power_plant_blocks materialized-view definition mismatch.';
    END IF;
END
$contract$;

COMMENT ON MATERIALIZED VIEW smard.power_plant_blocks IS
    'Distinct SMARD power-plant and block labels from imported generation data.';

COMMIT;
