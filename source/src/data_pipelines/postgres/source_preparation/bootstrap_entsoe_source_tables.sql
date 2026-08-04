-- Canonical raw ENTSO-E source tables.
-- Idempotent for the exact current contract; incompatible relations fail closed.

BEGIN;

CREATE SCHEMA IF NOT EXISTS entsoe;

CREATE TABLE IF NOT EXISTS entsoe.actual_generation (
    "timestamp" timestamp with time zone NOT NULL,
    "Biomass_Actual Aggregated" double precision,
    "Fossil Brown coal/Lignite_Actual Aggregated" double precision,
    "Fossil Brown coal/Lignite_Actual Consumption" double precision,
    "Fossil Coal-derived gas_Actual Aggregated" double precision,
    "Fossil Coal-derived gas_Actual Consumption" double precision,
    "Fossil Gas_Actual Aggregated" double precision,
    "Fossil Gas_Actual Consumption" double precision,
    "Fossil Hard coal_Actual Aggregated" double precision,
    "Fossil Hard coal_Actual Consumption" double precision,
    "Fossil Oil_Actual Aggregated" double precision,
    "Fossil Oil_Actual Consumption" double precision,
    "Geothermal_Actual Aggregated" double precision,
    "Hydro Pumped Storage_Actual Aggregated" double precision,
    "Hydro Pumped Storage_Actual Consumption" double precision,
    "Hydro Run-of-river and poundage_Actual Aggregated" double precision,
    "Hydro Run-of-river and poundage_Actual Consumption" double precision,
    "Hydro Water Reservoir_Actual Aggregated" double precision,
    "Hydro Water Reservoir_Actual Consumption" double precision,
    "Nuclear_Actual Aggregated" double precision,
    "Nuclear_Actual Consumption" double precision,
    "Other_Actual Aggregated" double precision,
    "Other renewable_Actual Aggregated" double precision,
    "Solar_Actual Aggregated" double precision,
    "Waste_Actual Aggregated" double precision,
    "Waste_Actual Consumption" double precision,
    "Wind Offshore_Actual Aggregated" double precision,
    "Wind Onshore_Actual Aggregated" double precision,
    "Solar_Actual Consumption" double precision,
    "Other renewable_Actual Consumption" double precision,
    "Wind Onshore_Actual Consumption" double precision,
    CONSTRAINT pk_entsoe_actual_generation PRIMARY KEY ("timestamp")
);

CREATE TABLE IF NOT EXISTS entsoe.allocated_eic_codes (
    "mRID" character varying(50) NOT NULL,
    "docStatus.value" text,
    "attributeInstanceComponent.attribute" text,
    "long_Names.name" text,
    "display_Names.name" text,
    "lastRequest_DateAndOrTime.date" text,
    "deactivationRequested_DateAndOrTime.date" text,
    "eICCode_MarketParticipant.streetAddress.townDetail" text,
    "eICCode_MarketParticipant.vATCode_Names.name" text,
    "eICCode_MarketParticipant.aCERCode_Names.name" text,
    "description" text,
    "eICResponsible_MarketParticipant.mRID" text,
    "Function_Names.name" text,
    "eICParent_MarketDocument.mRID" text,
    CONSTRAINT pk_entsoe_allocated_eic_codes PRIMARY KEY ("mRID")
);

CREATE TABLE IF NOT EXISTS entsoe.day_ahead_load_forecast_dedicated_renewables (
    "timestamp" timestamp with time zone NOT NULL,
    total_forecast_mw double precision,
    solar_forecast_mw double precision NOT NULL,
    wind_offshore_forecast_mw double precision,
    wind_onshore_forecast_mw double precision NOT NULL,
    CONSTRAINT pk_entsoe_day_ahead_load_renewables PRIMARY KEY ("timestamp")
);

CREATE TABLE IF NOT EXISTS entsoe.day_ahead_prices (
    "timestamp" timestamp with time zone NOT NULL,
    price_eur_mwh double precision NOT NULL,
    CONSTRAINT pk_entsoe_day_ahead_prices PRIMARY KEY ("timestamp")
);

CREATE TABLE IF NOT EXISTS entsoe.unavailability_metadata (
    m_rid character varying(50) NOT NULL,
    revision_number integer NOT NULL,
    doc_type text,
    created_at timestamp with time zone,
    doc_status text,
    ts_start timestamp with time zone,
    ts_end timestamp with time zone,
    business_type text,
    "MapCode" text,
    "MapTypeCode" text,
    "EIC" text,
    resource_eic text,
    resource_name text,
    resource_location text,
    psr_type text,
    gen_unit_eic text,
    gen_unit_name text,
    nominal_power_mw numeric,
    CONSTRAINT pk_entsoe_unavailability_metadata
        PRIMARY KEY (m_rid, revision_number)
);

CREATE TABLE IF NOT EXISTS entsoe.unavailability_periods (
    m_rid character varying(50) NOT NULL,
    revision_number integer NOT NULL,
    period_start timestamp with time zone NOT NULL,
    period_end timestamp with time zone NOT NULL,
    available_mw numeric,
    CONSTRAINT pk_entsoe_unavailability_periods
        PRIMARY KEY (m_rid, revision_number, period_start, period_end)
);

CREATE TABLE IF NOT EXISTS entsoe.week_ahead_load_forecast (
    "timestamp" timestamp with time zone NOT NULL,
    min_forecasted_load_mw double precision NOT NULL,
    max_forecasted_load_mw double precision NOT NULL,
    CONSTRAINT pk_entsoe_week_ahead_load_forecast PRIMARY KEY ("timestamp")
);

DO $contract$
DECLARE
    expected_contract record;
    relation_oid oid;
    actual_relation_kind "char";
    actual_columns text[];
    actual_primary_key text[];
BEGIN
    FOR expected_contract IN
        SELECT *
        FROM (
            VALUES
                (
                    'entsoe.actual_generation',
                    ARRAY[
                        'timestamp:timestamp with time zone:NO',
                        'Biomass_Actual Aggregated:double precision:YES',
                        'Fossil Brown coal/Lignite_Actual Aggregated:double precision:YES',
                        'Fossil Brown coal/Lignite_Actual Consumption:double precision:YES',
                        'Fossil Coal-derived gas_Actual Aggregated:double precision:YES',
                        'Fossil Coal-derived gas_Actual Consumption:double precision:YES',
                        'Fossil Gas_Actual Aggregated:double precision:YES',
                        'Fossil Gas_Actual Consumption:double precision:YES',
                        'Fossil Hard coal_Actual Aggregated:double precision:YES',
                        'Fossil Hard coal_Actual Consumption:double precision:YES',
                        'Fossil Oil_Actual Aggregated:double precision:YES',
                        'Fossil Oil_Actual Consumption:double precision:YES',
                        'Geothermal_Actual Aggregated:double precision:YES',
                        'Hydro Pumped Storage_Actual Aggregated:double precision:YES',
                        'Hydro Pumped Storage_Actual Consumption:double precision:YES',
                        'Hydro Run-of-river and poundage_Actual Aggregated:double precision:YES',
                        'Hydro Run-of-river and poundage_Actual Consumption:double precision:YES',
                        'Hydro Water Reservoir_Actual Aggregated:double precision:YES',
                        'Hydro Water Reservoir_Actual Consumption:double precision:YES',
                        'Nuclear_Actual Aggregated:double precision:YES',
                        'Nuclear_Actual Consumption:double precision:YES',
                        'Other_Actual Aggregated:double precision:YES',
                        'Other renewable_Actual Aggregated:double precision:YES',
                        'Solar_Actual Aggregated:double precision:YES',
                        'Waste_Actual Aggregated:double precision:YES',
                        'Waste_Actual Consumption:double precision:YES',
                        'Wind Offshore_Actual Aggregated:double precision:YES',
                        'Wind Onshore_Actual Aggregated:double precision:YES',
                        'Solar_Actual Consumption:double precision:YES',
                        'Other renewable_Actual Consumption:double precision:YES',
                        'Wind Onshore_Actual Consumption:double precision:YES'
                    ]::text[],
                    ARRAY['timestamp']::text[]
                ),
                (
                    'entsoe.allocated_eic_codes',
                    ARRAY[
                        'mRID:character varying(50):NO',
                        'docStatus.value:text:YES',
                        'attributeInstanceComponent.attribute:text:YES',
                        'long_Names.name:text:YES',
                        'display_Names.name:text:YES',
                        'lastRequest_DateAndOrTime.date:text:YES',
                        'deactivationRequested_DateAndOrTime.date:text:YES',
                        'eICCode_MarketParticipant.streetAddress.townDetail:text:YES',
                        'eICCode_MarketParticipant.vATCode_Names.name:text:YES',
                        'eICCode_MarketParticipant.aCERCode_Names.name:text:YES',
                        'description:text:YES',
                        'eICResponsible_MarketParticipant.mRID:text:YES',
                        'Function_Names.name:text:YES',
                        'eICParent_MarketDocument.mRID:text:YES'
                    ]::text[],
                    ARRAY['mRID']::text[]
                ),
                (
                    'entsoe.day_ahead_load_forecast_dedicated_renewables',
                    ARRAY[
                        'timestamp:timestamp with time zone:NO',
                        'total_forecast_mw:double precision:YES',
                        'solar_forecast_mw:double precision:NO',
                        'wind_offshore_forecast_mw:double precision:YES',
                        'wind_onshore_forecast_mw:double precision:NO'
                    ]::text[],
                    ARRAY['timestamp']::text[]
                ),
                (
                    'entsoe.day_ahead_prices',
                    ARRAY[
                        'timestamp:timestamp with time zone:NO',
                        'price_eur_mwh:double precision:NO'
                    ]::text[],
                    ARRAY['timestamp']::text[]
                ),
                (
                    'entsoe.unavailability_metadata',
                    ARRAY[
                        'm_rid:character varying(50):NO',
                        'revision_number:integer:NO',
                        'doc_type:text:YES',
                        'created_at:timestamp with time zone:YES',
                        'doc_status:text:YES',
                        'ts_start:timestamp with time zone:YES',
                        'ts_end:timestamp with time zone:YES',
                        'business_type:text:YES',
                        'MapCode:text:YES',
                        'MapTypeCode:text:YES',
                        'EIC:text:YES',
                        'resource_eic:text:YES',
                        'resource_name:text:YES',
                        'resource_location:text:YES',
                        'psr_type:text:YES',
                        'gen_unit_eic:text:YES',
                        'gen_unit_name:text:YES',
                        'nominal_power_mw:numeric:YES'
                    ]::text[],
                    ARRAY['m_rid', 'revision_number']::text[]
                ),
                (
                    'entsoe.unavailability_periods',
                    ARRAY[
                        'm_rid:character varying(50):NO',
                        'revision_number:integer:NO',
                        'period_start:timestamp with time zone:NO',
                        'period_end:timestamp with time zone:NO',
                        'available_mw:numeric:YES'
                    ]::text[],
                    ARRAY[
                        'm_rid',
                        'revision_number',
                        'period_start',
                        'period_end'
                    ]::text[]
                ),
                (
                    'entsoe.week_ahead_load_forecast',
                    ARRAY[
                        'timestamp:timestamp with time zone:NO',
                        'min_forecasted_load_mw:double precision:NO',
                        'max_forecasted_load_mw:double precision:NO'
                    ]::text[],
                    ARRAY['timestamp']::text[]
                )
        ) AS contracts(relation_name, expected_columns, expected_primary_key)
    LOOP
        relation_oid := to_regclass(expected_contract.relation_name);

        SELECT relation.relkind
        INTO actual_relation_kind
        FROM pg_class AS relation
        WHERE relation.oid = relation_oid;

        IF actual_relation_kind IS DISTINCT FROM 'r'::"char" THEN
            RAISE EXCEPTION
                '% must be an ordinary table, found relkind %.',
                expected_contract.relation_name,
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
        WHERE attribute.attrelid = relation_oid
          AND attribute.attnum > 0
          AND NOT attribute.attisdropped;

        IF actual_columns IS DISTINCT FROM expected_contract.expected_columns THEN
            RAISE EXCEPTION
                '% column contract mismatch: %',
                expected_contract.relation_name,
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
        WHERE constraint_record.conrelid = relation_oid
          AND constraint_record.contype = 'p';

        IF actual_primary_key IS DISTINCT FROM
                expected_contract.expected_primary_key THEN
            RAISE EXCEPTION
                '% primary-key contract mismatch: %',
                expected_contract.relation_name,
                actual_primary_key;
        END IF;
    END LOOP;
END
$contract$;

CREATE INDEX IF NOT EXISTS idx_unavailability_periods_mrid_revision
    ON entsoe.unavailability_periods (m_rid, revision_number);
CREATE INDEX IF NOT EXISTS idx_unavailability_periods_period_start
    ON entsoe.unavailability_periods (period_start);
CREATE INDEX IF NOT EXISTS idx_unavailability_periods_period_end
    ON entsoe.unavailability_periods (period_end);

DO $index_contract$
DECLARE
    expected_index record;
    index_oid oid;
    actual_index_columns text[];
    actual_table_oid oid;
    actual_access_method name;
    actual_is_unique boolean;
    actual_is_valid boolean;
    actual_is_ready boolean;
    actual_has_predicate boolean;
    actual_has_expression boolean;
BEGIN
    FOR expected_index IN
        SELECT *
        FROM (
            VALUES
                (
                    'idx_unavailability_periods_mrid_revision',
                    ARRAY['m_rid', 'revision_number']::text[]
                ),
                (
                    'idx_unavailability_periods_period_start',
                    ARRAY['period_start']::text[]
                ),
                (
                    'idx_unavailability_periods_period_end',
                    ARRAY['period_end']::text[]
                )
        ) AS indexes(index_name, expected_columns)
    LOOP
        index_oid := to_regclass('entsoe.' || expected_index.index_name);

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
        WHERE index_definition.indexrelid = index_oid;

        IF actual_index_columns IS DISTINCT FROM expected_index.expected_columns
           OR actual_table_oid IS DISTINCT FROM
                'entsoe.unavailability_periods'::regclass::oid
           OR actual_access_method IS DISTINCT FROM 'btree'::name
           OR actual_is_unique IS DISTINCT FROM false
           OR actual_is_valid IS DISTINCT FROM true
           OR actual_is_ready IS DISTINCT FROM true
           OR actual_has_predicate IS DISTINCT FROM false
           OR actual_has_expression IS DISTINCT FROM false THEN
            RAISE EXCEPTION
                'entsoe.% index contract mismatch.',
                expected_index.index_name;
        END IF;
    END LOOP;
END
$index_contract$;

COMMENT ON TABLE entsoe.actual_generation IS
    'Raw ENTSO-E actual generation data by timestamp and energy carrier.';
COMMENT ON TABLE entsoe.allocated_eic_codes IS
    'List of EIC codes allocated by ENTSO-E with associated metadata.';
COMMENT ON TABLE entsoe.day_ahead_load_forecast_dedicated_renewables IS
    'ENTSO-E A01 total-load and renewable generation forecasts in MW; documented source nulls are preserved.';
COMMENT ON COLUMN
    entsoe.day_ahead_load_forecast_dedicated_renewables.wind_offshore_forecast_mw IS
    'A01 offshore-wind forecast in MW; ENTSO-E has a documented 96-quarter-hour source gap on 2015-01-04 Europe/Berlin.';
COMMENT ON TABLE entsoe.day_ahead_prices IS
    'ENTSO-E day-ahead prices at their native delivery resolution.';
COMMENT ON TABLE entsoe.unavailability_metadata IS
    'Metadata for ENTSO-E unavailability events and affected power plant units.';
COMMENT ON TABLE entsoe.unavailability_periods IS
    'Period and availability values for ENTSO-E unavailability events.';
COMMENT ON TABLE entsoe.week_ahead_load_forecast IS
    'Daily ENTSO-E week-ahead load forecast with one minimum/maximum pair at Europe/Berlin local midnight.';

COMMIT;
