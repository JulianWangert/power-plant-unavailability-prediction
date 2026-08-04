-- Canonical ENTSO-E power-plant scope views.
-- Transaction ownership belongs to the outage rebuild runner.

DO $dependency_contract$
DECLARE
    relation_kind "char";
BEGIN
    SELECT relation.relkind
    INTO relation_kind
    FROM pg_class AS relation
    WHERE relation.oid = to_regclass('entsoe.unavailability_metadata');

    IF relation_kind IS DISTINCT FROM 'r'::"char" THEN
        RAISE EXCEPTION
            'entsoe.unavailability_metadata must be an ordinary table before outage scope views are rebuilt, found relkind %.',
            relation_kind;
    END IF;
END
$dependency_contract$;

-- Scope view: entsoe.outage_power_plants
CREATE OR REPLACE VIEW entsoe.outage_power_plants AS
SELECT DISTINCT ON (t.resource_eic) t.resource_eic,
    t."MapCode",
    t."MapTypeCode",
    t."EIC",
    t.resource_name,
    t.resource_location,
    t.psr_type,
    t.gen_unit_eic,
    t.gen_unit_name,
    t.nominal_power_mw,
    t.ts_start::date AS "letzte Aenderung"
FROM entsoe.unavailability_metadata t
WHERE t.resource_eic IS NOT NULL
  AND t.ts_start < '2026-05-01 00:00:00+02'::timestamp with time zone
ORDER BY t.resource_eic, t.ts_start;

COMMENT ON VIEW entsoe.outage_power_plants IS
    'View listing distinct plant units with ENTSO-E outage metadata before the modelling cutoff, without business-type or PSR-type scope filtering.';

-- Scope view: entsoe.psr_type_outage_power_plants
CREATE OR REPLACE VIEW entsoe.psr_type_outage_power_plants AS
WITH filter_list AS (
    SELECT DISTINCT unavailability_metadata.resource_eic
    FROM entsoe.unavailability_metadata
    WHERE unavailability_metadata.psr_type = ANY (
          ARRAY[
              'Fossil Brown coal/Lignite'::text,
              'Fossil Coal-derived gas'::text,
              'Fossil Gas'::text,
              'Fossil Hard coal'::text,
              'Fossil Oil'::text,
              'Waste'::text
          ]
      )
)
SELECT DISTINCT ON (t.resource_eic) t.resource_eic,
    t."MapCode",
    t."MapTypeCode",
    t."EIC",
    t.resource_name,
    t.resource_location,
    t.psr_type,
    t.gen_unit_eic,
    t.gen_unit_name,
    t.nominal_power_mw,
    t.ts_start::date AS "letzte Aenderung"
FROM entsoe.unavailability_metadata t
JOIN filter_list f ON t.resource_eic = f.resource_eic
WHERE t.ts_start < '2026-05-01 00:00:00+02'::timestamp with time zone
ORDER BY t.resource_eic, t.ts_start;

COMMENT ON VIEW entsoe.psr_type_outage_power_plants IS
    'View listing distinct plant units with ENTSO-E outage metadata and relevant fossil or waste PSR types before the modelling cutoff, without restricting to unplanned outages.';

-- Scope view: entsoe.unplanned_outage_power_plants
CREATE OR REPLACE VIEW entsoe.unplanned_outage_power_plants AS
WITH filter_list AS (
    SELECT DISTINCT unavailability_metadata.resource_eic
    FROM entsoe.unavailability_metadata
    WHERE unavailability_metadata.business_type = 'Unplanned outage'
      AND unavailability_metadata.psr_type = ANY (
          ARRAY[
              'Fossil Brown coal/Lignite'::text,
              'Fossil Coal-derived gas'::text,
              'Fossil Gas'::text,
              'Fossil Hard coal'::text,
              'Fossil Oil'::text,
              'Waste'::text
          ]
      )
)
SELECT DISTINCT ON (t.resource_eic) t.resource_eic,
    t."MapCode",
    t."MapTypeCode",
    t."EIC",
    t.resource_name,
    t.resource_location,
    t.psr_type,
    t.gen_unit_eic,
    t.gen_unit_name,
    t.nominal_power_mw,
    t.ts_start::date AS "letzte Aenderung"
FROM entsoe.unavailability_metadata t
JOIN filter_list f ON t.resource_eic = f.resource_eic
WHERE t.ts_start < '2026-05-01 00:00:00+02'::timestamp with time zone
ORDER BY t.resource_eic, t.ts_start;

COMMENT ON VIEW entsoe.unplanned_outage_power_plants IS
    'View listing the distinct plant units affected by unplanned outages.';

DO $scope_contract$
DECLARE
    scope_relation text;
    relation_kind "char";
    actual_columns text[];
    expected_columns constant text[] := ARRAY[
        'resource_eic:text',
        'MapCode:text',
        'MapTypeCode:text',
        'EIC:text',
        'resource_name:text',
        'resource_location:text',
        'psr_type:text',
        'gen_unit_eic:text',
        'gen_unit_name:text',
        'nominal_power_mw:numeric',
        'letzte Aenderung:date'
    ]::text[];
BEGIN
    FOREACH scope_relation IN ARRAY ARRAY[
        'entsoe.outage_power_plants',
        'entsoe.psr_type_outage_power_plants',
        'entsoe.unplanned_outage_power_plants'
    ]::text[] LOOP
        SELECT relation.relkind
        INTO relation_kind
        FROM pg_class AS relation
        WHERE relation.oid = to_regclass(scope_relation);

        IF relation_kind IS DISTINCT FROM 'v'::"char" THEN
            RAISE EXCEPTION
                '% must be an ordinary view, found relkind %.',
                scope_relation,
                relation_kind;
        END IF;

        SELECT array_agg(
            format(
                '%s:%s',
                attribute.attname,
                pg_catalog.format_type(
                    attribute.atttypid,
                    attribute.atttypmod
                )
            )
            ORDER BY attribute.attnum
        )
        INTO actual_columns
        FROM pg_attribute AS attribute
        WHERE attribute.attrelid = to_regclass(scope_relation)
          AND attribute.attnum > 0
          AND NOT attribute.attisdropped;

        IF actual_columns IS DISTINCT FROM expected_columns THEN
            RAISE EXCEPTION
                '% column contract mismatch: %',
                scope_relation,
                actual_columns;
        END IF;
    END LOOP;
END
$scope_contract$;
