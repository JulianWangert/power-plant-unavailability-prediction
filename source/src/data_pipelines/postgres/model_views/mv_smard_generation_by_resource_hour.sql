-- SMARD plant-generation bridge for resource-level model rows.
-- The existing match table remains the source of truth; this materialization
-- only combines accepted matches with complete UTC generation hours.

CREATE INDEX IF NOT EXISTS power_plant_generation_kraftwerk_timestamp_idx
    ON smard.power_plant_generation ("Kraftwerk", "Timestamp");

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM smard.power_plant_generation
        WHERE "Timestamp" IS DISTINCT FROM date_bin(
            INTERVAL '15 minutes',
            "Timestamp",
            TIMESTAMPTZ '1970-01-01 00:00:00+00'
        )
    ) THEN
        RAISE EXCEPTION
            'SMARD generation contains timestamps outside the absolute UTC quarter-hour grid.';
    END IF;
END $$;

DROP MATERIALIZED VIEW IF EXISTS analytics.smard_generation_by_resource_hour;

CREATE MATERIALIZED VIEW analytics.smard_generation_by_resource_hour
TABLESPACE pg_default
AS WITH current_geo_resources AS MATERIALIZED (
    SELECT DISTINCT resource_eic::text AS resource_eic
    FROM geo.evaluable_power_plant_gauge_station_matches
), accepted_matches AS MATERIALIZED (
    SELECT
        matches.geo_resource_eic::text AS resource_eic,
        matches.smard_kraftwerk_raw::text AS smard_power_plant,
        matches.match_score::double precision AS smard_match_score,
        count(*) OVER (
            PARTITION BY matches.smard_kraftwerk_raw
        )::bigint AS smard_matched_resource_count
    FROM smard.accepted_power_plant_name_matches AS matches
    JOIN current_geo_resources AS geo
      ON geo.resource_eic = matches.geo_resource_eic
), generation_quarter_hour_by_plant AS MATERIALIZED (
    SELECT
        generation."Kraftwerk"::text AS smard_power_plant,
        generation."Timestamp" AS source_timestamp,
        sum(generation."Leistung_MW") AS smard_generation_mw,
        count(*)::bigint AS smard_generation_row_count,
        count(DISTINCT generation."Block")::bigint AS smard_block_count
    FROM smard.power_plant_generation AS generation
    WHERE generation."Leistung_MW" IS NOT NULL
    GROUP BY generation."Kraftwerk", generation."Timestamp"
), matched_quarter_hours AS MATERIALIZED (
    SELECT
        matches.resource_eic,
        matches.smard_power_plant,
        matches.smard_match_score,
        matches.smard_matched_resource_count,
        generation.source_timestamp,
        generation.smard_generation_mw,
        generation.smard_generation_row_count,
        generation.smard_block_count
    FROM accepted_matches AS matches
    JOIN generation_quarter_hour_by_plant AS generation
      ON generation.smard_power_plant = matches.smard_power_plant
)
SELECT
    resource_eic,
    smard_power_plant,
    date_trunc('hour', source_timestamp, 'UTC') + INTERVAL '1 hour' AS "timestamp",
    avg(smard_generation_mw) AS smard_generation_mw,
    sum(smard_generation_row_count)::bigint AS smard_generation_row_count,
    max(smard_block_count)::bigint AS smard_block_count,
    count(DISTINCT source_timestamp)::bigint AS smard_generation_quarter_count,
    smard_match_score,
    smard_matched_resource_count
FROM matched_quarter_hours
GROUP BY
    resource_eic,
    smard_power_plant,
    smard_match_score,
    smard_matched_resource_count,
    date_trunc('hour', source_timestamp, 'UTC')
HAVING count(DISTINCT source_timestamp) = 4
WITH DATA;

CREATE UNIQUE INDEX smard_generation_by_resource_hour_resource_timestamp_uidx
    ON analytics.smard_generation_by_resource_hour (resource_eic, "timestamp");

CREATE INDEX smard_generation_by_resource_hour_plant_timestamp_idx
    ON analytics.smard_generation_by_resource_hour (smard_power_plant, "timestamp");

ANALYZE analytics.smard_generation_by_resource_hour;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM analytics.smard_generation_by_resource_hour
        WHERE smard_generation_quarter_count <> 4
    ) THEN
        RAISE EXCEPTION
            'SMARD generation bridge violates the complete four-quarter contract.';
    END IF;
END $$;

COMMENT ON MATERIALIZED VIEW analytics.smard_generation_by_resource_hour IS
    'Resource-hour bridge from the preserved SMARD match relation to complete plant-generation UTC hours; plant totals are shared context and are not allocated to EIC units.';
COMMENT ON COLUMN analytics.smard_generation_by_resource_hour.smard_generation_mw IS
    'Mean of four complete quarter-hour plant totals after summing all non-null SMARD block values per plant and quarter-hour.';
COMMENT ON COLUMN analytics.smard_generation_by_resource_hour.smard_matched_resource_count IS
    'Number of currently accepted geo resources sharing this plant-level SMARD generation series.';
