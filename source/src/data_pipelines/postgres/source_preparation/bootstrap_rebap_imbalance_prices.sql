-- market.rebap_imbalance_prices
-- Canonical reBAP source-table bootstrap; incompatible relations fail closed.

BEGIN;

CREATE SCHEMA IF NOT EXISTS market;

CREATE TABLE IF NOT EXISTS market.rebap_imbalance_prices (
    "timestamp" timestamp with time zone NOT NULL,
    rebap_preis double precision,
    nrv_saldo_mw double precision,
    CONSTRAINT pk_market_rebap_imbalance_prices PRIMARY KEY ("timestamp")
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
    WHERE relation_schema.nspname = 'market'
      AND relation.relname = 'rebap_imbalance_prices';

    IF actual_relation_kind IS DISTINCT FROM 'r'::"char" THEN
        RAISE EXCEPTION
            'market.rebap_imbalance_prices must be an ordinary table, found relkind %.',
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
    WHERE attribute.attrelid = 'market.rebap_imbalance_prices'::regclass
      AND attribute.attnum > 0
      AND NOT attribute.attisdropped;

    IF actual_columns IS DISTINCT FROM ARRAY[
        'timestamp:timestamp with time zone:NO',
        'rebap_preis:double precision:YES',
        'nrv_saldo_mw:double precision:YES'
    ]::text[] THEN
        RAISE EXCEPTION
            'market.rebap_imbalance_prices column contract mismatch: %',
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
            'market.rebap_imbalance_prices'::regclass
      AND constraint_record.contype = 'p';

    IF actual_primary_key IS DISTINCT FROM ARRAY['timestamp']::text[] THEN
        RAISE EXCEPTION
            'market.rebap_imbalance_prices primary-key contract mismatch: %',
            actual_primary_key;
    END IF;
END
$contract$;

COMMENT ON TABLE market.rebap_imbalance_prices IS
    'Netztransparenz reBAP point-cloud data with imbalance energy prices and NRV balance values by timestamp.';

COMMIT;
