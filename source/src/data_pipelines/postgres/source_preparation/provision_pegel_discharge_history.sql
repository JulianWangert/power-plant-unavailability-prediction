-- pegel_online.discharge_history
-- Future-work source; excluded from the current submission rebuild.
-- Safe, idempotent raw-table bootstrap; existing relations are validated, never replaced.

BEGIN;

CREATE SCHEMA IF NOT EXISTS pegel_online;

CREATE TABLE IF NOT EXISTS pegel_online.discharge_history (
    "timestamp" timestamp with time zone NOT NULL,
    pegel_nr character varying(50) NOT NULL,
    value numeric,
    CONSTRAINT discharge_history_pkey PRIMARY KEY (pegel_nr, "timestamp")
);

DO $contract$
DECLARE
    actual_columns text[];
    actual_primary_key text[];
BEGIN
    SELECT array_agg(
        format(
            '%s:%s:%s:%s',
            column_name,
            data_type,
            COALESCE(character_maximum_length::text, ''),
            is_nullable
        )
        ORDER BY ordinal_position
    )
    INTO actual_columns
    FROM information_schema.columns
    WHERE table_schema = 'pegel_online'
      AND table_name = 'discharge_history';

    IF actual_columns IS DISTINCT FROM ARRAY[
        'timestamp:timestamp with time zone::NO',
        'pegel_nr:character varying:50:NO',
        'value:numeric::YES'
    ]::text[] THEN
        RAISE EXCEPTION
            'pegel_online.discharge_history column contract mismatch: %',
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
    WHERE constraint_record.conrelid = 'pegel_online.discharge_history'::regclass
      AND constraint_record.contype = 'p';

    IF actual_primary_key IS DISTINCT FROM ARRAY['pegel_nr', 'timestamp']::text[] THEN
        RAISE EXCEPTION
            'pegel_online.discharge_history primary-key contract mismatch: %',
            actual_primary_key;
    END IF;
END
$contract$;

COMMENT ON TABLE pegel_online.discharge_history IS
    'Validated PegelOnline long-run discharge (Q) history by station and timestamp; values use m³/s.';
COMMENT ON COLUMN pegel_online.discharge_history.pegel_nr IS
    'Station number validated against zeitreiheninformation.txt before import.';

COMMIT;
