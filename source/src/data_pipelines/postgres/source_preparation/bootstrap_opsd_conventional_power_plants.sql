-- geo.opsd_conventional_power_plants_de
-- Canonical OPSD source-table bootstrap; incompatible relations fail closed.

BEGIN;

CREATE SCHEMA IF NOT EXISTS geo;

CREATE TABLE IF NOT EXISTS geo.opsd_conventional_power_plants_de (
    id text,
    name_bnetza text,
    block_bnetza text,
    name_uba text,
    company text,
    street text,
    postcode text,
    city text,
    state text,
    country text,
    capacity_net_bnetza numeric(14,4),
    capacity_gross_uba numeric(14,4),
    energy_source text,
    technology text,
    chp boolean,
    chp_capacity_uba numeric(14,4),
    commissioned bigint,
    commissioned_original text,
    retrofit bigint,
    shutdown bigint,
    status text,
    type text,
    lat numeric(10,6),
    lon numeric(10,6),
    eic_code_plant text,
    eic_code_block text,
    efficiency_data numeric(8,5),
    efficiency_source text,
    efficiency_estimate numeric(8,5),
    energy_source_level_1 text,
    energy_source_level_2 text,
    energy_source_level_3 text,
    eeg boolean,
    network_node text,
    voltage text,
    network_operator text,
    merge_comment text,
    comment text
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
      AND relation.relname = 'opsd_conventional_power_plants_de';

    IF actual_relation_kind IS DISTINCT FROM 'r'::"char" THEN
        RAISE EXCEPTION
            'geo.opsd_conventional_power_plants_de must be an ordinary table, found relkind %.',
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
            'geo.opsd_conventional_power_plants_de'::regclass
      AND attribute.attnum > 0
      AND NOT attribute.attisdropped;

    IF actual_columns IS DISTINCT FROM ARRAY[
        'id:text:YES',
        'name_bnetza:text:YES',
        'block_bnetza:text:YES',
        'name_uba:text:YES',
        'company:text:YES',
        'street:text:YES',
        'postcode:text:YES',
        'city:text:YES',
        'state:text:YES',
        'country:text:YES',
        'capacity_net_bnetza:numeric(14,4):YES',
        'capacity_gross_uba:numeric(14,4):YES',
        'energy_source:text:YES',
        'technology:text:YES',
        'chp:boolean:YES',
        'chp_capacity_uba:numeric(14,4):YES',
        'commissioned:bigint:YES',
        'commissioned_original:text:YES',
        'retrofit:bigint:YES',
        'shutdown:bigint:YES',
        'status:text:YES',
        'type:text:YES',
        'lat:numeric(10,6):YES',
        'lon:numeric(10,6):YES',
        'eic_code_plant:text:YES',
        'eic_code_block:text:YES',
        'efficiency_data:numeric(8,5):YES',
        'efficiency_source:text:YES',
        'efficiency_estimate:numeric(8,5):YES',
        'energy_source_level_1:text:YES',
        'energy_source_level_2:text:YES',
        'energy_source_level_3:text:YES',
        'eeg:boolean:YES',
        'network_node:text:YES',
        'voltage:text:YES',
        'network_operator:text:YES',
        'merge_comment:text:YES',
        'comment:text:YES'
    ]::text[] THEN
        RAISE EXCEPTION
            'geo.opsd_conventional_power_plants_de column contract mismatch: %',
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
            'geo.opsd_conventional_power_plants_de'::regclass
      AND constraint_record.contype = 'p';

    IF actual_primary_key IS NOT NULL THEN
        RAISE EXCEPTION
            'geo.opsd_conventional_power_plants_de primary-key contract mismatch: expected none, found %',
            actual_primary_key;
    END IF;
END
$contract$;

COMMENT ON TABLE geo.opsd_conventional_power_plants_de IS
    'Imported OPSD data for German conventional power plants with coordinates and EIC codes. No primary key is enforced because id and name/block combinations are not unique in the imported snapshot.';

COMMIT;
