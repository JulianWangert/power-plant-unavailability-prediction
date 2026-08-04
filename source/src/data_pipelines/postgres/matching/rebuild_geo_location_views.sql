-- Canonical, fail-closed resource-location and nearest-gauge rebuild.
-- Executed inside the model rebuild transaction after dependent model relations
-- have been dropped.

CREATE TABLE IF NOT EXISTS geo.resource_location_reviews (
    resource_eic text NOT NULL,
    reviewed_source text NOT NULL,
    selected_lat numeric(10, 6) NOT NULL,
    selected_lon numeric(10, 6) NOT NULL,
    review_status text NOT NULL,
    reviewed_by text NOT NULL,
    reviewed_at timestamp with time zone NOT NULL,
    decision_reason text NOT NULL,
    evidence_url_1 text,
    evidence_url_2 text,
    evidence_url_3 text,
    CONSTRAINT resource_location_reviews_pkey
        PRIMARY KEY (resource_eic, reviewed_source, reviewed_at),
    CONSTRAINT resource_location_reviews_source_check
        CHECK (reviewed_source IN ('manual', 'mastr', 'opsd')),
    CONSTRAINT resource_location_reviews_status_check
        CHECK (review_status = 'accepted'),
    CONSTRAINT resource_location_reviews_lat_check
        CHECK (selected_lat BETWEEN -90 AND 90),
    CONSTRAINT resource_location_reviews_lon_check
        CHECK (selected_lon BETWEEN -180 AND 180)
);

COMMENT ON TABLE geo.resource_location_reviews IS
    'Versioned coordinate decisions for otherwise ambiguous resource locations; persisted rows must match the repository decision contract.';
COMMENT ON COLUMN geo.resource_location_reviews.reviewed_source IS
    'Coordinate source whose ambiguous candidate set was reviewed.';
COMMENT ON COLUMN geo.resource_location_reviews.decision_reason IS
    'Human-readable evidence summary for the persisted coordinate decision.';

DO $review_contract$
DECLARE
    invalid_count bigint;
BEGIN
    SELECT count(*)
    INTO invalid_count
    FROM (
        VALUES
            ('resource_eic', 'text'),
            ('reviewed_source', 'text'),
            ('selected_lat', 'numeric'),
            ('selected_lon', 'numeric'),
            ('review_status', 'text'),
            ('reviewed_by', 'text'),
            ('reviewed_at', 'timestamp with time zone'),
            ('decision_reason', 'text'),
            ('evidence_url_1', 'text'),
            ('evidence_url_2', 'text'),
            ('evidence_url_3', 'text')
    ) AS expected(column_name, data_type)
    LEFT JOIN information_schema.columns actual
      ON actual.table_schema = 'geo'
     AND actual.table_name = 'resource_location_reviews'
     AND actual.column_name = expected.column_name
     AND actual.data_type = expected.data_type
    WHERE actual.column_name IS NULL;

    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'geo.resource_location_reviews is missing % required columns or types.',
            invalid_count;
    END IF;

    IF (
        SELECT array_agg(
                   key_usage.column_name::text
                   ORDER BY key_usage.ordinal_position
               )
        FROM information_schema.table_constraints constraints
        JOIN information_schema.key_column_usage key_usage
          ON key_usage.constraint_schema = constraints.constraint_schema
         AND key_usage.constraint_name = constraints.constraint_name
         AND key_usage.table_schema = constraints.table_schema
         AND key_usage.table_name = constraints.table_name
        WHERE constraints.table_schema = 'geo'
          AND constraints.table_name = 'resource_location_reviews'
          AND constraints.constraint_type = 'PRIMARY KEY'
    ) IS DISTINCT FROM ARRAY[
        'resource_eic',
        'reviewed_source',
        'reviewed_at'
    ]::text[] THEN
        RAISE EXCEPTION
            'geo.resource_location_reviews must use primary key (resource_eic, reviewed_source, reviewed_at).';
    END IF;
END $review_contract$;

INSERT INTO geo.resource_location_reviews (
    resource_eic,
    reviewed_source,
    selected_lat,
    selected_lon,
    review_status,
    reviewed_by,
    reviewed_at,
    decision_reason,
    evidence_url_1,
    evidence_url_2,
    evidence_url_3
)
VALUES
    (
        '11WD2WBWK000317H',
        'opsd',
        52.442230,
        10.764540,
        'accepted',
        'repository geo audit 2026-07-19',
        TIMESTAMPTZ '2026-07-19 00:00:00+00',
        'Both public MaStR block-EIC records and the operator place HKW West in Wolfsburg; the selected OPSD candidate is approximately 0.14 km from the official block coordinates.',
        'https://www.marktstammdatenregister.de/MaStR/Einheit/Detail/IndexOeffentlich/2227891',
        'https://www.marktstammdatenregister.de/MaStR/Einheit/Detail/IndexOeffentlich/2237383',
        'https://www.volkswagen-group.com/de/pressemitteilungen/volkswagen-ag-stellt-heizkraftwerk-west-auf-erdgas-um-16148'
    ),
    (
        '11WD7BEEC5XHAKW5',
        'opsd',
        51.491000,
        6.727490,
        'accepted',
        'repository geo audit 2026-07-19',
        TIMESTAMPTZ '2026-07-19 00:00:00+00',
        'Both OPSD coordinates describe the same Duisburg-Hamborn site and produce the same nearest station and <30 km eligibility decision; retain the previously active candidate explicitly.',
        NULL,
        NULL,
        NULL
    ),
    (
        '11WD7BISC5GKW23O',
        'opsd',
        50.026426,
        8.237935,
        'accepted',
        'repository geo audit 2026-07-19',
        TIMESTAMPTZ '2026-07-19 00:00:00+00',
        'Both OPSD coordinates describe the same Mainz-Wiesbaden site and produce the same nearest station and <30 km eligibility decision; retain the previously active candidate explicitly.',
        NULL,
        NULL,
        NULL
    ),
    (
        '11WD7NEUR-B-KW-B',
        'opsd',
        51.036500,
        6.613320,
        'accepted',
        'repository geo audit 2026-07-19',
        TIMESTAMPTZ '2026-07-19 00:00:00+00',
        'Both OPSD coordinates describe the same Neurath site and produce the same nearest station and <30 km eligibility decision; retain the previously active candidate explicitly.',
        NULL,
        NULL,
        NULL
    ),
    (
        '11WD7NORF5G--KWG',
        'opsd',
        51.221160,
        6.731930,
        'accepted',
        'repository geo audit 2026-07-19',
        TIMESTAMPTZ '2026-07-19 00:00:00+00',
        'Both OPSD coordinates describe the same Düsseldorf-Lausward site and produce the same nearest station and <30 km eligibility decision; retain the previously active candidate explicitly.',
        NULL,
        NULL,
        NULL
    ),
    (
        '11WD8BOXB1L----J',
        'opsd',
        51.419180,
        14.569800,
        'accepted',
        'repository geo audit 2026-07-19',
        TIMESTAMPTZ '2026-07-19 00:00:00+00',
        'Both OPSD coordinates describe the same Boxberg site and remain outside the <30 km eligibility boundary; retain the previously active candidate explicitly.',
        NULL,
        NULL,
        NULL
    )
ON CONFLICT (resource_eic, reviewed_source, reviewed_at) DO NOTHING;

DO $review_seed$
DECLARE
    invalid_count bigint;
BEGIN
    SELECT count(*)
    INTO invalid_count
    FROM (
        VALUES
            (
                '11WD2WBWK000317H'::text,
                52.442230::numeric,
                10.764540::numeric
            ),
            ('11WD7BEEC5XHAKW5', 51.491000, 6.727490),
            ('11WD7BISC5GKW23O', 50.026426, 8.237935),
            ('11WD7NEUR-B-KW-B', 51.036500, 6.613320),
            ('11WD7NORF5G--KWG', 51.221160, 6.731930),
            ('11WD8BOXB1L----J', 51.419180, 14.569800)
    ) AS expected(resource_eic, selected_lat, selected_lon)
    LEFT JOIN geo.resource_location_reviews review
      ON review.resource_eic = expected.resource_eic
     AND review.reviewed_source = 'opsd'
     AND review.selected_lat = expected.selected_lat
     AND review.selected_lon = expected.selected_lon
     AND review.review_status = 'accepted'
     AND review.reviewed_by = 'repository geo audit 2026-07-19'
     AND review.reviewed_at = TIMESTAMPTZ '2026-07-19 00:00:00+00'
    WHERE review.resource_eic IS NULL;

    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            '% persisted OPSD location reviews conflict with the six versioned repository decisions.',
            invalid_count;
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM geo.resource_location_reviews review
        WHERE review.resource_eic = '11WD2WBWK000317H'
          AND review.evidence_url_1 = 'https://www.marktstammdatenregister.de/MaStR/Einheit/Detail/IndexOeffentlich/2227891'
          AND review.evidence_url_2 = 'https://www.marktstammdatenregister.de/MaStR/Einheit/Detail/IndexOeffentlich/2237383'
          AND review.evidence_url_3 = 'https://www.volkswagen-group.com/de/pressemitteilungen/volkswagen-ag-stellt-heizkraftwerk-west-auf-erdgas-um-16148'
    ) THEN
        RAISE EXCEPTION
            'Persisted HKW West review does not retain the three versioned evidence URLs.';
    END IF;
END $review_seed$;

DROP MATERIALIZED VIEW IF EXISTS geo.evaluable_power_plant_gauge_station_matches;
DROP MATERIALIZED VIEW IF EXISTS geo.power_plant_gauge_station_matches;

CREATE OR REPLACE VIEW geo.resource_location_candidates AS
SELECT
    plants.resource_eic,
    'manual'::text AS location_source,
    1::integer AS source_priority,
    manual."Breitengrad (Lat)"::numeric AS lat,
    manual."Längengrad (Long)"::numeric AS lon,
    concat(
        'geo.manual_power_plant_location_matches:',
        COALESCE(manual."Kraftwerk Name", plants.resource_name, plants.resource_eic)
    ) AS source_reference,
    manual.source_url_1,
    manual.source_url_2,
    NULL::text AS source_url_3,
    'manual coordinate record'::text AS candidate_decision,
    COALESCE(
        manual."Breitengrad (Lat)" BETWEEN -90 AND 90
        AND manual."Längengrad (Long)" BETWEEN -180 AND 180,
        false
    ) AS candidate_coordinate_valid
FROM entsoe.unplanned_outage_power_plants plants
JOIN geo.manual_power_plant_location_matches manual
  ON manual."Resource EIC" = plants.resource_eic

UNION ALL

SELECT
    plants.resource_eic,
    'mastr'::text AS location_source,
    2::integer AS source_priority,
    units."Koordinate: Breitengrad (WGS84)"::numeric AS lat,
    units."Koordinate: Längengrad (WGS84)"::numeric AS lon,
    concat('MaStR unit:', matches.mastr_einheit_id) AS source_reference,
    NULL::text AS source_url_1,
    NULL::text AS source_url_2,
    NULL::text AS source_url_3,
    matches.decision_reason AS candidate_decision,
    COALESCE(
        units."Koordinate: Breitengrad (WGS84)" BETWEEN -90 AND 90
        AND units."Koordinate: Längengrad (WGS84)" BETWEEN -180 AND 180,
        false
    ) AS candidate_coordinate_valid
FROM entsoe.unplanned_outage_power_plants plants
JOIN geo.mastr_name_matches matches
  ON matches.entsoe_mrid = plants.resource_eic
JOIN geo.mastr_units units
  ON units."MaStR-Nr. der Einheit" = matches.mastr_einheit_id
WHERE matches.accepted_by_policy = 1::numeric
  AND matches.requires_manual_review IS FALSE
  AND matches.mastr_einheit_id IS NOT NULL

UNION ALL

SELECT
    plants.resource_eic,
    'opsd'::text AS location_source,
    3::integer AS source_priority,
    candidates.lat::numeric AS lat,
    candidates.lon::numeric AS lon,
    'geo.opsd_conventional_power_plants_de'::text AS source_reference,
    NULL::text AS source_url_1,
    NULL::text AS source_url_2,
    NULL::text AS source_url_3,
    'exact OPSD plant-EIC candidate'::text AS candidate_decision,
    COALESCE(
        candidates.lat BETWEEN -90 AND 90
        AND candidates.lon BETWEEN -180 AND 180,
        false
    ) AS candidate_coordinate_valid
FROM entsoe.unplanned_outage_power_plants plants
JOIN (
    SELECT DISTINCT
        opsd.lat,
        opsd.lon,
        opsd.eic_code_plant
    FROM geo.opsd_conventional_power_plants_de opsd
    WHERE opsd.eic_code_plant IS NOT NULL
) candidates
  ON candidates.eic_code_plant = plants.resource_eic;

COMMENT ON VIEW geo.resource_location_candidates IS
    'Raw coordinate candidates for outage-relevant resources with explicit source priority manual, accepted MaStR, then OPSD.';

CREATE OR REPLACE VIEW geo.resource_location_resolutions AS
WITH source_rollup AS (
    SELECT
        candidates.resource_eic,
        candidates.location_source,
        candidates.source_priority,
        count(*)::integer AS source_row_count,
        count(DISTINCT (candidates.lat, candidates.lon)) FILTER (
            WHERE candidates.candidate_coordinate_valid
        )::integer AS coordinate_candidate_count,
        bool_or(NOT candidates.candidate_coordinate_valid)
            AS has_invalid_coordinate,
        min(candidates.lat) FILTER (
            WHERE candidates.candidate_coordinate_valid
        ) AS unique_lat,
        min(candidates.lon) FILTER (
            WHERE candidates.candidate_coordinate_valid
        ) AS unique_lon,
        string_agg(
            DISTINCT candidates.source_reference,
            ', ' ORDER BY candidates.source_reference
        ) AS candidate_source_references,
        string_agg(
            DISTINCT candidates.source_url_1,
            ', ' ORDER BY candidates.source_url_1
        ) FILTER (WHERE candidates.source_url_1 IS NOT NULL) AS candidate_url_1,
        string_agg(
            DISTINCT candidates.source_url_2,
            ', ' ORDER BY candidates.source_url_2
        ) FILTER (WHERE candidates.source_url_2 IS NOT NULL) AS candidate_url_2,
        string_agg(
            DISTINCT candidates.source_url_3,
            ', ' ORDER BY candidates.source_url_3
        ) FILTER (WHERE candidates.source_url_3 IS NOT NULL) AS candidate_url_3
    FROM geo.resource_location_candidates candidates
    GROUP BY
        candidates.resource_eic,
        candidates.location_source,
        candidates.source_priority
), annotated AS (
    SELECT
        rollup.*,
        review.resource_eic AS review_resource_eic,
        review.selected_lat AS review_lat,
        review.selected_lon AS review_lon,
        review.evidence_url_1 AS review_url_1,
        review.evidence_url_2 AS review_url_2,
        review.evidence_url_3 AS review_url_3,
        EXISTS (
            SELECT 1
            FROM geo.resource_location_candidates candidate
            WHERE candidate.resource_eic = rollup.resource_eic
              AND candidate.location_source = rollup.location_source
              AND candidate.candidate_coordinate_valid
              AND candidate.lat = review.selected_lat
              AND candidate.lon = review.selected_lon
        ) AS review_matches_candidate
    FROM source_rollup rollup
    LEFT JOIN LATERAL (
        SELECT current_review.*
        FROM geo.resource_location_reviews current_review
        WHERE current_review.resource_eic = rollup.resource_eic
          AND current_review.reviewed_source = rollup.location_source
          AND current_review.review_status = 'accepted'
        ORDER BY current_review.reviewed_at DESC
        LIMIT 1
    ) review ON true
)
SELECT
    annotated.resource_eic,
    annotated.location_source,
    annotated.source_priority,
    annotated.source_row_count,
    annotated.coordinate_candidate_count,
    CASE
        WHEN annotated.has_invalid_coordinate THEN NULL::numeric
        WHEN annotated.review_resource_eic IS NOT NULL
             AND annotated.review_matches_candidate
            THEN annotated.review_lat
        WHEN annotated.coordinate_candidate_count = 1
            THEN annotated.unique_lat
        ELSE NULL::numeric
    END AS lat,
    CASE
        WHEN annotated.has_invalid_coordinate THEN NULL::numeric
        WHEN annotated.review_resource_eic IS NOT NULL
             AND annotated.review_matches_candidate
            THEN annotated.review_lon
        WHEN annotated.coordinate_candidate_count = 1
            THEN annotated.unique_lon
        ELSE NULL::numeric
    END AS lon,
    CASE
        WHEN annotated.review_resource_eic IS NOT NULL
             AND annotated.review_matches_candidate
            THEN concat(
                'geo.resource_location_reviews:',
                annotated.resource_eic
            )
        ELSE annotated.candidate_source_references
    END AS source_reference,
    CASE
        WHEN annotated.review_resource_eic IS NOT NULL
             AND annotated.review_matches_candidate
            THEN annotated.review_url_1
        ELSE annotated.candidate_url_1
    END AS source_url_1,
    CASE
        WHEN annotated.review_resource_eic IS NOT NULL
             AND annotated.review_matches_candidate
            THEN annotated.review_url_2
        ELSE annotated.candidate_url_2
    END AS source_url_2,
    CASE
        WHEN annotated.review_resource_eic IS NOT NULL
             AND annotated.review_matches_candidate
            THEN annotated.review_url_3
        ELSE annotated.candidate_url_3
    END AS source_url_3,
    CASE
        WHEN annotated.has_invalid_coordinate
            THEN concat('invalid_', annotated.location_source, '_coordinate')
        WHEN annotated.review_resource_eic IS NOT NULL
             AND NOT annotated.review_matches_candidate
            THEN concat('invalid_', annotated.location_source, '_review')
        WHEN annotated.location_source = 'manual'
             AND annotated.review_resource_eic IS NOT NULL
             AND annotated.review_matches_candidate
            THEN 'accepted_manual_reviewed'
        WHEN annotated.location_source = 'manual'
             AND annotated.coordinate_candidate_count = 1
            THEN 'accepted_manual'
        WHEN annotated.location_source = 'manual'
            THEN 'ambiguous_manual'
        WHEN annotated.location_source = 'mastr'
             AND annotated.review_resource_eic IS NOT NULL
             AND annotated.review_matches_candidate
            THEN 'accepted_mastr_reviewed'
        WHEN annotated.location_source = 'mastr'
             AND annotated.coordinate_candidate_count = 1
            THEN 'accepted_mastr'
        WHEN annotated.location_source = 'mastr'
            THEN 'ambiguous_mastr'
        WHEN annotated.location_source = 'opsd'
             AND annotated.review_resource_eic IS NOT NULL
             AND annotated.review_matches_candidate
            THEN 'accepted_opsd_reviewed'
        WHEN annotated.location_source = 'opsd'
             AND annotated.coordinate_candidate_count = 1
            THEN 'accepted_opsd_unique'
        ELSE 'ambiguous_opsd'
    END AS review_status,
    CASE
        WHEN annotated.has_invalid_coordinate THEN false
        WHEN annotated.review_resource_eic IS NOT NULL
            THEN annotated.review_matches_candidate
        ELSE annotated.coordinate_candidate_count = 1
    END AS is_resolved,
    CASE
        WHEN annotated.has_invalid_coordinate
            THEN 'At least one row from the selected source has invalid coordinates.'
        WHEN annotated.review_resource_eic IS NOT NULL
             AND NOT annotated.review_matches_candidate
            THEN 'The persisted review does not match a current source candidate.'
        WHEN annotated.review_resource_eic IS NOT NULL
             AND annotated.review_matches_candidate
            THEN 'A versioned review selected one current source candidate.'
        WHEN annotated.coordinate_candidate_count = 1
            THEN 'The source has exactly one distinct valid coordinate pair.'
        ELSE 'The source has multiple distinct coordinates and no accepted review.'
    END AS resolution_reason
FROM annotated;

COMMENT ON VIEW geo.resource_location_resolutions IS
    'One fail-closed resolution per resource and source; ambiguity is retained as status and never resolved by row order.';

CREATE OR REPLACE VIEW geo.resource_locations AS
WITH opsd_plant_identities AS (
    SELECT DISTINCT opsd.eic_code_plant AS resource_eic
    FROM geo.opsd_conventional_power_plants_de opsd
    WHERE opsd.eic_code_plant IS NOT NULL
), opsd_plant_2016 AS (
    SELECT
        opsd.eic_code_plant AS resource_eic,
        sum(opsd.capacity_net_bnetza) AS nominal_power_mw
    FROM geo.opsd_conventional_power_plants_de opsd
    WHERE opsd.eic_code_plant IS NOT NULL
      AND opsd.capacity_net_bnetza > 0::numeric
      AND (opsd.commissioned IS NULL OR opsd.commissioned <= 2016)
      AND (opsd.shutdown IS NULL OR opsd.shutdown >= 2016)
    GROUP BY opsd.eic_code_plant
    HAVING sum(opsd.capacity_net_bnetza) > 0::numeric
), latest_unavailability_metadata AS (
    SELECT DISTINCT ON (metadata.m_rid)
        metadata.m_rid,
        metadata.resource_eic,
        metadata.gen_unit_eic
    FROM entsoe.unavailability_metadata metadata
    ORDER BY
        metadata.m_rid,
        metadata.revision_number DESC NULLS LAST,
        metadata.created_at DESC NULLS LAST
), resource_gen_units AS (
    SELECT
        plants.resource_eic,
        count(DISTINCT metadata.gen_unit_eic)
            FILTER (WHERE metadata.gen_unit_eic IS NOT NULL) AS gen_unit_count,
        min(metadata.gen_unit_eic)
            FILTER (WHERE metadata.gen_unit_eic IS NOT NULL) AS only_gen_unit_eic
    FROM entsoe.unplanned_outage_power_plants plants
    LEFT JOIN latest_unavailability_metadata metadata
      ON metadata.resource_eic = plants.resource_eic
    GROUP BY plants.resource_eic
), unique_opsd_blocks AS (
    SELECT
        opsd.eic_code_block,
        min(opsd.capacity_net_bnetza) AS capacity_net_bnetza,
        min(opsd.commissioned) AS commissioned,
        min(opsd.shutdown) AS shutdown
    FROM geo.opsd_conventional_power_plants_de opsd
    WHERE opsd.eic_code_block IS NOT NULL
    GROUP BY opsd.eic_code_block
    HAVING count(*) = 1
), canonical_opsd_identity AS (
    SELECT
        plants.resource_eic,
        CASE
            WHEN plant_identity.resource_eic IS NOT NULL THEN 'plant'::text
            WHEN resource_gen_units.gen_unit_count = 1
             AND unique_block.eic_code_block IS NOT NULL THEN 'block'::text
            ELSE NULL::text
        END AS opsd_match_level,
        CASE
            WHEN plant_identity.resource_eic IS NOT NULL
                THEN plants.resource_eic
            WHEN resource_gen_units.gen_unit_count = 1
             AND unique_block.eic_code_block IS NOT NULL
                THEN resource_gen_units.only_gen_unit_eic
            ELSE NULL::text
        END AS opsd_match_eic
    FROM entsoe.unplanned_outage_power_plants plants
    LEFT JOIN opsd_plant_identities plant_identity
      ON plant_identity.resource_eic = plants.resource_eic
    LEFT JOIN resource_gen_units
      ON resource_gen_units.resource_eic = plants.resource_eic
    LEFT JOIN unique_opsd_blocks unique_block
      ON unique_block.eic_code_block = resource_gen_units.only_gen_unit_eic
), unique_opsd_blocks_2016 AS (
    SELECT
        unique_block.eic_code_block,
        unique_block.capacity_net_bnetza AS nominal_power_mw
    FROM unique_opsd_blocks unique_block
    WHERE unique_block.capacity_net_bnetza > 0::numeric
      AND (
          unique_block.commissioned IS NULL
          OR unique_block.commissioned <= 2016
      )
      AND (
          unique_block.shutdown IS NULL
          OR unique_block.shutdown >= 2016
      )
), resource_identity AS (
    SELECT
        identity.resource_eic,
        identity.opsd_match_level,
        identity.opsd_match_eic,
        CASE
            WHEN identity.opsd_match_level = 'plant'::text
                THEN plant_capacity.nominal_power_mw
            WHEN identity.opsd_match_level = 'block'::text
                THEN block_capacity.nominal_power_mw
            ELSE NULL::numeric
        END AS nominal_power_mw,
        CASE
            WHEN identity.opsd_match_level = 'plant'::text
             AND plant_capacity.resource_eic IS NOT NULL
                THEN 'opsd_plant_2016'::text
            WHEN identity.opsd_match_level = 'block'::text
             AND block_capacity.eic_code_block IS NOT NULL
                THEN 'opsd_single_block_2016'::text
            ELSE NULL::text
        END AS nominal_power_mw_source
    FROM canonical_opsd_identity identity
    LEFT JOIN opsd_plant_2016 plant_capacity
      ON identity.opsd_match_level = 'plant'::text
     AND plant_capacity.resource_eic = identity.opsd_match_eic
    LEFT JOIN unique_opsd_blocks_2016 block_capacity
      ON identity.opsd_match_level = 'block'::text
     AND block_capacity.eic_code_block = identity.opsd_match_eic
)
SELECT
    plants.resource_eic,
    plants."MapCode",
    plants."MapTypeCode",
    plants."EIC",
    plants.resource_name,
    plants.resource_location,
    plants.psr_type,
    plants.gen_unit_eic,
    plants.gen_unit_name,
    plants.nominal_power_mw AS entsoe_nominal_power_mw,
    identity.opsd_match_level,
    identity.opsd_match_eic,
    identity.nominal_power_mw,
    identity.nominal_power_mw_source,
    identity.nominal_power_mw IS NULL AS nominal_power_mw_missing,
    plants."letzte Aenderung",
    selected.lat,
    selected.lon,
    selected.location_source,
    selected.source_priority AS location_source_priority,
    COALESCE(selected.review_status, 'missing') AS location_review_status,
    COALESCE(selected.coordinate_candidate_count, 0)
        AS location_candidate_count,
    selected.source_reference AS location_source_reference,
    selected.source_url_1 AS location_source_url_1,
    selected.source_url_2 AS location_source_url_2,
    selected.source_url_3 AS location_source_url_3,
    COALESCE(selected.is_resolved, false) AS location_is_resolved,
    COALESCE(
        selected.resolution_reason,
        'No manual, accepted MaStR, or OPSD coordinate candidate exists.'
    ) AS location_resolution_reason
FROM entsoe.unplanned_outage_power_plants plants
JOIN resource_identity identity USING (resource_eic)
LEFT JOIN LATERAL (
    SELECT resolution.*
    FROM geo.resource_location_resolutions resolution
    WHERE resolution.resource_eic = plants.resource_eic
    ORDER BY resolution.source_priority
    LIMIT 1
) selected ON true;

COMMENT ON VIEW geo.resource_locations IS
    'Canonical one-row-per-resource location, OPSD identity, and static-capacity contract. Manual coordinates have priority over accepted MaStR and OPSD; ambiguity blocks fallback.';

CREATE MATERIALIZED VIEW geo.power_plant_gauge_station_matches
TABLESPACE pg_default
AS
WITH opsd_enrichment AS (
    SELECT
        opsd.eic_code_plant,
        max(opsd.name_bnetza) AS name_bnetza,
        max(opsd.company) AS company,
        max(opsd.street) AS street,
        max(opsd.postcode) AS postcode,
        max(opsd.city) AS city,
        max(opsd.state) AS state,
        max(opsd.status) AS status
    FROM geo.opsd_conventional_power_plants_de opsd
    WHERE opsd.eic_code_plant IS NOT NULL
    GROUP BY opsd.eic_code_plant
), mastr_mapping AS (
    SELECT DISTINCT ON (resolution.resource_eic)
        resolution.resource_eic AS entsoe_mrid,
        units."Anzeige-Name der Einheit",
        units."Betriebs-Status",
        units."Bundesland",
        units."Postleitzahl",
        units."Ort",
        units."Straße",
        units."Name des Anlagenbetreibers (nur Org.)"
    FROM geo.resource_location_resolutions resolution
    JOIN geo.mastr_name_matches matches
      ON matches.entsoe_mrid = resolution.resource_eic
    JOIN geo.mastr_units units
      ON units."MaStR-Nr. der Einheit" = matches.mastr_einheit_id
     AND units."Koordinate: Breitengrad (WGS84)" = resolution.lat
     AND units."Koordinate: Längengrad (WGS84)" = resolution.lon
    WHERE resolution.location_source = 'mastr'
      AND resolution.is_resolved
      AND matches.accepted_by_policy = 1::numeric
      AND matches.requires_manual_review IS FALSE
      AND matches.mastr_einheit_id IS NOT NULL
    ORDER BY
        resolution.resource_eic,
        matches.mastr_einheit_id,
        matches.entsoe_rowid
), power_plants AS (
    SELECT
        locations.resource_eic,
        locations."MapCode",
        locations."MapTypeCode",
        locations."EIC",
        locations.resource_name,
        locations.resource_location,
        locations.psr_type,
        locations.gen_unit_eic,
        locations.gen_unit_name,
        locations.entsoe_nominal_power_mw,
        locations.opsd_match_level,
        locations.opsd_match_eic,
        locations.nominal_power_mw,
        locations.nominal_power_mw_source,
        locations.nominal_power_mw_missing,
        locations."letzte Aenderung",
        locations.lat,
        locations.lon,
        COALESCE(
            NULLIF(opsd.name_bnetza, ''::text),
            NULLIF(mastr."Anzeige-Name der Einheit", ''::text),
            locations.resource_name
        ) AS name_bnetza,
        COALESCE(
            NULLIF(opsd.company, ''::text),
            mastr."Name des Anlagenbetreibers (nur Org.)"
        ) AS company,
        COALESCE(NULLIF(opsd.street, ''::text), mastr."Straße") AS street,
        COALESCE(NULLIF(opsd.postcode, ''::text), mastr."Postleitzahl") AS postcode,
        COALESCE(NULLIF(opsd.city, ''::text), mastr."Ort") AS city,
        COALESCE(NULLIF(opsd.state, ''::text), mastr."Bundesland") AS state,
        COALESCE(NULLIF(opsd.status, ''::text), mastr."Betriebs-Status") AS status,
        opsd.eic_code_plant
    FROM geo.resource_locations locations
    LEFT JOIN opsd_enrichment opsd
      ON opsd.eic_code_plant = locations.resource_eic
    LEFT JOIN mastr_mapping mastr
      ON mastr.entsoe_mrid = locations.resource_eic
    WHERE locations.location_is_resolved
)
SELECT
    plants.resource_eic,
    plants."MapCode",
    plants."MapTypeCode",
    plants."EIC",
    plants.resource_name,
    plants.resource_location,
    plants.psr_type,
    plants.gen_unit_eic,
    plants.gen_unit_name,
    plants.entsoe_nominal_power_mw,
    plants.opsd_match_level,
    plants.opsd_match_eic,
    plants.nominal_power_mw,
    plants.nominal_power_mw_source,
    plants.nominal_power_mw_missing,
    plants."letzte Aenderung",
    plants.lat,
    plants.lon,
    plants.name_bnetza,
    plants.company,
    plants.street,
    plants.postcode,
    plants.city,
    plants.state,
    plants.status,
    plants.eic_code_plant,
    nearest.nearest_station_uuid,
    nearest.nearest_station_number,
    nearest.nearest_station_shortname,
    nearest.nearest_station_longname,
    nearest.nearest_station_km,
    nearest.nearest_station_agency,
    nearest.nearest_station_longitude,
    nearest.nearest_station_latitude,
    nearest.nearest_station_water_shortname,
    nearest.nearest_station_water_longname,
    nearest.nearest_station_valid_from,
    nearest.nearest_station_valid_to,
    nearest.distance_to_station_km
FROM power_plants plants
CROSS JOIN LATERAL (
    SELECT
        candidate.uuid AS nearest_station_uuid,
        candidate.number AS nearest_station_number,
        candidate.shortname AS nearest_station_shortname,
        candidate.longname AS nearest_station_longname,
        candidate.km AS nearest_station_km,
        candidate.agency AS nearest_station_agency,
        candidate.longitude AS nearest_station_longitude,
        candidate.latitude AS nearest_station_latitude,
        candidate.water_shortname AS nearest_station_water_shortname,
        candidate.water_longname AS nearest_station_water_longname,
        candidate.valid_from AS nearest_station_valid_from,
        candidate.valid_to AS nearest_station_valid_to,
        candidate.distance_to_station_km
    FROM (
        SELECT
            stations.*,
            2.0::double precision * 6371.0088::double precision * asin(
                sqrt(
                    GREATEST(
                        0.0::double precision,
                        LEAST(
                            1.0::double precision,
                            power(
                                sin(
                                    radians(
                                        stations.latitude::double precision
                                        - plants.lat::double precision
                                    ) / 2.0::double precision
                                ),
                                2
                            )
                            + cos(radians(plants.lat::double precision))
                            * cos(radians(stations.latitude::double precision))
                            * power(
                                sin(
                                    radians(
                                        stations.longitude::double precision
                                        - plants.lon::double precision
                                    ) / 2.0::double precision
                                ),
                                2
                            )
                        )
                    )
                )
            ) AS distance_to_station_km
        FROM pegel_online.stations_with_sufficient_water_level_history_15min stations
        WHERE plants.lat IS NOT NULL
          AND plants.lon IS NOT NULL
          AND stations.latitude IS NOT NULL
          AND stations.longitude IS NOT NULL
    ) candidate
    ORDER BY
        candidate.distance_to_station_km,
        candidate.number,
        candidate.uuid
    LIMIT 1
) nearest
WITH DATA;

CREATE UNIQUE INDEX power_plant_gauge_station_matches_resource_eic_idx
    ON geo.power_plant_gauge_station_matches (resource_eic);

COMMENT ON MATERIALIZED VIEW geo.power_plant_gauge_station_matches IS
    'Canonical resolved resource locations enriched with the nearest sufficiently covered PegelOnline station, ordered by exact Haversine distance and stable station keys.';

CREATE MATERIALIZED VIEW geo.evaluable_power_plant_gauge_station_matches
TABLESPACE pg_default
AS
SELECT
    matches.resource_eic,
    matches."MapCode",
    matches."MapTypeCode",
    matches."EIC",
    matches.resource_name,
    matches.resource_location,
    matches.psr_type,
    matches.gen_unit_eic,
    matches.gen_unit_name,
    matches.entsoe_nominal_power_mw,
    matches.opsd_match_level,
    matches.opsd_match_eic,
    matches.nominal_power_mw,
    matches.nominal_power_mw_source,
    matches.nominal_power_mw_missing,
    matches."letzte Aenderung",
    matches.lat,
    matches.lon,
    matches.name_bnetza,
    matches.company,
    matches.street,
    matches.postcode,
    matches.city,
    matches.state,
    matches.status,
    matches.eic_code_plant,
    matches.nearest_station_uuid,
    matches.nearest_station_number,
    matches.nearest_station_shortname,
    matches.nearest_station_longname,
    matches.nearest_station_km,
    matches.nearest_station_agency,
    matches.nearest_station_longitude,
    matches.nearest_station_latitude,
    matches.nearest_station_water_shortname,
    matches.nearest_station_water_longname,
    matches.nearest_station_valid_from,
    matches.nearest_station_valid_to,
    matches.distance_to_station_km
FROM geo.power_plant_gauge_station_matches matches
WHERE matches.distance_to_station_km < 30::double precision
WITH DATA;

CREATE UNIQUE INDEX evaluable_power_plant_gauge_station_matches_resource_eic_idx
    ON geo.evaluable_power_plant_gauge_station_matches (resource_eic);

COMMENT ON MATERIALIZED VIEW geo.evaluable_power_plant_gauge_station_matches IS
    'Resolved power plants whose exact nearest sufficiently covered PegelOnline station is less than 30 kilometers away.';

DO $postbuild$
DECLARE
    invalid_count bigint;
    total_resources bigint;
    plant_matches bigint;
    block_matches bigint;
    missing_matches bigint;
BEGIN
    SELECT count(*)
    INTO invalid_count
    FROM (
        SELECT DISTINCT ON (history.resource_eic, history.reviewed_source)
            history.*
        FROM geo.resource_location_reviews history
        WHERE history.review_status = 'accepted'
        ORDER BY
            history.resource_eic,
            history.reviewed_source,
            history.reviewed_at DESC
    ) review
    WHERE review.review_status = 'accepted'
      AND NOT EXISTS (
            SELECT 1
            FROM geo.resource_location_candidates candidate
            WHERE candidate.resource_eic = review.resource_eic
              AND candidate.location_source = review.reviewed_source
              AND candidate.candidate_coordinate_valid
              AND candidate.lat = review.selected_lat
              AND candidate.lon = review.selected_lon
      );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            '% current accepted resource-location reviews do not match a current source candidate.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM (
        SELECT resource_eic
        FROM geo.resource_locations
        GROUP BY resource_eic
        HAVING count(*) <> 1
    ) duplicate_locations;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'geo.resource_locations contains non-unique rows for % resources.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM entsoe.unplanned_outage_power_plants expected
    FULL JOIN geo.resource_locations actual USING (resource_eic)
    WHERE expected.resource_eic IS NULL
       OR actual.resource_eic IS NULL;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'Canonical resource locations differ from the outage-resource key set at % keys.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM geo.resource_locations locations
    WHERE locations.location_is_resolved
          IS DISTINCT FROM (
              locations.lat IS NOT NULL AND locations.lon IS NOT NULL
          )
       OR locations.location_source_priority IS DISTINCT FROM (
            SELECT min(resolution.source_priority)
            FROM geo.resource_location_resolutions resolution
            WHERE resolution.resource_eic = locations.resource_eic
       );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'Canonical location priority or resolved-coordinate contract failed for % resources.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM geo.resource_locations locations
    WHERE locations.resource_eic IS NULL
       OR locations.nominal_power_mw_missing IS NULL
       OR (locations.nominal_power_mw IS NULL)
            IS DISTINCT FROM locations.nominal_power_mw_missing
       OR (locations.nominal_power_mw IS NULL)
            IS DISTINCT FROM (locations.nominal_power_mw_source IS NULL)
       OR (locations.opsd_match_level IS NULL)
            IS DISTINCT FROM (locations.opsd_match_eic IS NULL)
       OR (
            locations.opsd_match_level IS NOT NULL
            AND locations.opsd_match_level NOT IN ('plant', 'block')
       )
       OR (
            locations.nominal_power_mw IS NOT NULL
            AND locations.nominal_power_mw <= 0::numeric
       )
       OR (
            locations.nominal_power_mw_source IS NOT NULL
            AND locations.nominal_power_mw_source NOT IN (
                'opsd_plant_2016',
                'opsd_single_block_2016'
            )
       );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'Canonical resource identity/capacity values are invalid for % resources.',
            invalid_count;
    END IF;

    WITH latest_unavailability_metadata AS (
        SELECT DISTINCT ON (metadata.m_rid)
            metadata.m_rid,
            metadata.resource_eic,
            metadata.gen_unit_eic
        FROM entsoe.unavailability_metadata metadata
        ORDER BY
            metadata.m_rid,
            metadata.revision_number DESC NULLS LAST,
            metadata.created_at DESC NULLS LAST
    )
    SELECT count(*)
    INTO invalid_count
    FROM geo.resource_locations identity
    WHERE (
            identity.opsd_match_level = 'plant'
            AND (
                identity.opsd_match_eic IS DISTINCT FROM identity.resource_eic
                OR NOT EXISTS (
                    SELECT 1
                    FROM geo.opsd_conventional_power_plants_de opsd
                    WHERE opsd.eic_code_plant = identity.opsd_match_eic
                )
            )
          )
       OR (
            identity.opsd_match_level = 'block'
            AND (
                EXISTS (
                    SELECT 1
                    FROM geo.opsd_conventional_power_plants_de opsd
                    WHERE opsd.eic_code_plant = identity.resource_eic
                )
                OR 1 <> (
                    SELECT count(DISTINCT metadata.gen_unit_eic)
                    FROM latest_unavailability_metadata metadata
                    WHERE metadata.resource_eic = identity.resource_eic
                      AND metadata.gen_unit_eic IS NOT NULL
                )
                OR identity.opsd_match_eic IS DISTINCT FROM (
                    SELECT min(metadata.gen_unit_eic)
                    FROM latest_unavailability_metadata metadata
                    WHERE metadata.resource_eic = identity.resource_eic
                      AND metadata.gen_unit_eic IS NOT NULL
                )
                OR 1 <> (
                    SELECT count(*)
                    FROM geo.opsd_conventional_power_plants_de opsd
                    WHERE opsd.eic_code_block = identity.opsd_match_eic
                )
            )
          )
       OR (
            identity.nominal_power_mw_source = 'opsd_plant_2016'
            AND identity.opsd_match_level <> 'plant'
          )
       OR (
            identity.nominal_power_mw_source = 'opsd_single_block_2016'
            AND identity.opsd_match_level <> 'block'
          );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'Canonical OPSD identity rules failed for % resources.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM geo.resource_location_resolutions resolution
    WHERE resolution.location_source = 'opsd'
      AND resolution.coordinate_candidate_count > 1
      AND resolution.review_status <> 'accepted_opsd_reviewed'
      AND resolution.is_resolved;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            '% ambiguous OPSD resources were resolved without an accepted review.',
            invalid_count;
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM geo.resource_locations locations
        WHERE locations.resource_eic = '11WD2WBWK000317H'
          AND locations.location_source = 'opsd'
          AND locations.location_is_resolved
          AND locations.lat = 52.442230::numeric
          AND locations.lon = 10.764540::numeric
    ) THEN
        RAISE EXCEPTION
            'The reviewed HKW West OPSD candidate is not active at the documented Wolfsburg coordinates.';
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM (
        SELECT resource_eic
        FROM geo.power_plant_gauge_station_matches
        GROUP BY resource_eic
        HAVING count(*) <> 1
    ) duplicate_station_matches;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'Geo gauge matching has non-unique rows for % resources.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM (
        SELECT locations.resource_eic
        FROM geo.resource_locations locations
        WHERE locations.location_is_resolved
    ) expected
    FULL JOIN geo.power_plant_gauge_station_matches actual
      USING (resource_eic)
    WHERE expected.resource_eic IS NULL
       OR actual.resource_eic IS NULL;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'Geo gauge matching differs from the resolved resource key set at % keys.',
            invalid_count;
    END IF;

    SELECT
        count(*),
        count(*) FILTER (WHERE opsd_match_level = 'plant'),
        count(*) FILTER (WHERE opsd_match_level = 'block'),
        count(*) FILTER (WHERE opsd_match_level IS NULL)
    INTO
        total_resources,
        plant_matches,
        block_matches,
        missing_matches
    FROM geo.evaluable_power_plant_gauge_station_matches;
    -- The nearest valid stations for 11W0-0000-0708-1 and
    -- 11WD7HERN2S--KWU are 30.199 km and 30.539 km away, respectively, so
    -- both fail the strict distance_to_station_km < 30 cohort boundary.
    IF total_resources <> 70
       OR plant_matches <> 55
       OR block_matches <> 2
       OR missing_matches <> 13
    THEN
        RAISE EXCEPTION
            'Unexpected evaluable identity coverage: total=%, plant=%, block=%, missing=% (expected 70/55/2/13).',
            total_resources,
            plant_matches,
            block_matches,
            missing_matches;
    END IF;

    IF EXISTS (
        SELECT 1
        FROM (VALUES
            ('11W0-0000-0708-1'::text, '27700262'::text),
            ('11WD7HERN2S--KWU'::text, '27700262'::text)
        ) expected(resource_eic, nearest_station_number)
        WHERE NOT EXISTS (
            SELECT 1
            FROM geo.power_plant_gauge_station_matches actual
            WHERE actual.resource_eic = expected.resource_eic
              AND actual.nearest_station_number = expected.nearest_station_number
              AND actual.distance_to_station_km >= 30::double precision
        )
           OR EXISTS (
            SELECT 1
            FROM geo.evaluable_power_plant_gauge_station_matches actual
            WHERE actual.resource_eic = expected.resource_eic
        )
    ) THEN
        RAISE EXCEPTION
            'A frozen post-W-refresh resource unexpectedly re-entered or changed its >=30 km nearest-station assignment.';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM (VALUES
            (
                '11WD2WILK000286V'::text,
                '11WD2WILH0001255'::text,
                731::numeric
            ),
            (
                '11WD7MITB1C----N'::text,
                '11WD7MITB1C---A1'::text,
                726::numeric
            )
        ) expected(resource_eic, match_eic, nominal_power_mw)
        WHERE NOT EXISTS (
            SELECT 1
            FROM geo.evaluable_power_plant_gauge_station_matches actual
            WHERE actual.resource_eic = expected.resource_eic
              AND actual.opsd_match_level = 'block'
              AND actual.opsd_match_eic = expected.match_eic
              AND actual.nominal_power_mw = expected.nominal_power_mw
              AND actual.nominal_power_mw_source
                    = 'opsd_single_block_2016'
        )
    ) THEN
        RAISE EXCEPTION
            'A frozen canonical OPSD block identity or capacity changed unexpectedly.';
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM (
        SELECT *
        FROM geo.power_plant_gauge_station_matches
        WHERE distance_to_station_km < 30::double precision
    ) expected
    FULL JOIN geo.evaluable_power_plant_gauge_station_matches actual
      USING (resource_eic)
    WHERE expected.resource_eic IS NULL
       OR actual.resource_eic IS NULL
       OR to_jsonb(expected) IS DISTINCT FROM to_jsonb(actual);
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'Evaluable geo gauge materialization differs from its exact <30 km source for % rows.',
            invalid_count;
    END IF;
END $postbuild$;
