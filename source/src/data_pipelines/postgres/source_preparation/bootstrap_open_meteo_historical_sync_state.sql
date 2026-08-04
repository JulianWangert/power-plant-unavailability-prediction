-- open_meteo.historical_source_sync_state
-- Canonical empty-state bootstrap; incompatible existing relations fail closed.

CREATE SCHEMA IF NOT EXISTS open_meteo;

CREATE TABLE IF NOT EXISTS open_meteo.historical_source_sync_state (
    source_relation text NOT NULL,
    resource_eic character varying(50) NOT NULL,
    source_latitude double precision NOT NULL,
    source_longitude double precision NOT NULL,
    location_state_updated_at timestamp with time zone NOT NULL,
    CONSTRAINT historical_source_sync_state_pkey
        PRIMARY KEY (source_relation, resource_eic),
    CONSTRAINT historical_source_sync_state_source_check
        CHECK (source_relation IN (
            'open_meteo.historical_weather',
            'open_meteo.historical_weather_forecast'
        )),
    CONSTRAINT historical_source_sync_state_latitude_check
        CHECK (source_latitude BETWEEN -90.0 AND 90.0),
    CONSTRAINT historical_source_sync_state_longitude_check
        CHECK (source_longitude BETWEEN -180.0 AND 180.0)
);

DO $contract$
DECLARE
    actual_relation_kind "char";
    actual_columns text[];
    actual_primary_key text[];
    actual_constraints text[];
BEGIN
    SELECT relation.relkind
    INTO actual_relation_kind
    FROM pg_class AS relation
    JOIN pg_namespace AS relation_schema
      ON relation_schema.oid = relation.relnamespace
    WHERE relation_schema.nspname = 'open_meteo'
      AND relation.relname = 'historical_source_sync_state';

    IF actual_relation_kind IS DISTINCT FROM 'r'::"char" THEN
        RAISE EXCEPTION
            'open_meteo.historical_source_sync_state must be an ordinary table, found relkind %.',
            actual_relation_kind;
    END IF;

    SELECT array_agg(
        format(
            '%s|%s|%s',
            attribute.attname,
            pg_catalog.format_type(attribute.atttypid, attribute.atttypmod),
            CASE WHEN attribute.attnotnull THEN 'NO' ELSE 'YES' END
        )
        ORDER BY attribute.attnum
    )
    INTO actual_columns
    FROM pg_attribute AS attribute
    WHERE attribute.attrelid =
            'open_meteo.historical_source_sync_state'::regclass
      AND attribute.attnum > 0
      AND NOT attribute.attisdropped;

    IF actual_columns IS DISTINCT FROM ARRAY[
        'source_relation|text|NO',
        'resource_eic|character varying(50)|NO',
        'source_latitude|double precision|NO',
        'source_longitude|double precision|NO',
        'location_state_updated_at|timestamp with time zone|NO'
    ]::text[] THEN
        RAISE EXCEPTION
            'open_meteo.historical_source_sync_state column contract mismatch: %',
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
            'open_meteo.historical_source_sync_state'::regclass
      AND constraint_record.contype = 'p';

    IF actual_primary_key IS DISTINCT FROM
            ARRAY['source_relation', 'resource_eic']::text[] THEN
        RAISE EXCEPTION
            'open_meteo.historical_source_sync_state primary-key contract mismatch: %',
            actual_primary_key;
    END IF;

    SELECT array_agg(
        format(
            '%s|%s|%s',
            constraint_record.conname,
            constraint_record.contype,
            pg_get_constraintdef(constraint_record.oid, true)
        )
        ORDER BY constraint_record.conname
    )
    INTO actual_constraints
    FROM pg_constraint AS constraint_record
    WHERE constraint_record.conrelid =
            'open_meteo.historical_source_sync_state'::regclass
      AND constraint_record.contype <> 'n';

    IF actual_constraints IS DISTINCT FROM ARRAY[
        'historical_source_sync_state_latitude_check|c|CHECK (source_latitude >= ''-90.0''::numeric::double precision AND source_latitude <= 90.0::double precision)',
        'historical_source_sync_state_longitude_check|c|CHECK (source_longitude >= ''-180.0''::numeric::double precision AND source_longitude <= 180.0::double precision)',
        'historical_source_sync_state_pkey|p|PRIMARY KEY (source_relation, resource_eic)',
        'historical_source_sync_state_source_check|c|CHECK (source_relation = ANY (ARRAY[''open_meteo.historical_weather''::text, ''open_meteo.historical_weather_forecast''::text]))'
    ]::text[] THEN
        RAISE EXCEPTION
            'open_meteo.historical_source_sync_state constraint contract mismatch: %',
            actual_constraints;
    END IF;
END
$contract$;

COMMENT ON TABLE open_meteo.historical_source_sync_state IS
    'Coordinate provenance by historical Open-Meteo source relation and resource; initialized empty and updated only after atomic replacement.';
COMMENT ON COLUMN open_meteo.historical_source_sync_state.source_latitude IS
    'Latitude attributed to the stored resource weather rows.';
COMMENT ON COLUMN open_meteo.historical_source_sync_state.source_longitude IS
    'Longitude attributed to the stored resource weather rows.';
COMMENT ON COLUMN open_meteo.historical_source_sync_state.location_state_updated_at IS
    'Time when coordinate provenance was recorded after atomic replacement.';
