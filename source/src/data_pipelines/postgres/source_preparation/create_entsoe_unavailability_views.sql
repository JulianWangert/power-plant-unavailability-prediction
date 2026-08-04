-- Recreate ENTSO-E unavailability views and materialized views.
-- revision_number is stored as integer in metadata and period tables.

DROP MATERIALIZED VIEW IF EXISTS entsoe.unavailability_timeseries_cleaned;
DROP MATERIALIZED VIEW IF EXISTS entsoe.unavailability_timeseries;
DROP VIEW IF EXISTS entsoe.unavailability_latest;
DROP VIEW IF EXISTS entsoe.unavailability;

CREATE OR REPLACE VIEW entsoe.unavailability AS
SELECT
    m.m_rid,
    m.revision_number,
    m.created_at,
    m.doc_type,
    m.doc_status,
    m.business_type,
    m."MapCode",
    m."MapTypeCode",
    m."EIC",
    m.resource_eic,
    m.resource_name,
    m.resource_location,
    m.psr_type,
    m.gen_unit_eic,
    m.gen_unit_name,
    m.nominal_power_mw,
    p.available_mw,
    p.period_start,
    p.period_end
FROM entsoe.unavailability_metadata m
JOIN entsoe.unavailability_periods p
  ON m.m_rid = p.m_rid
 AND m.revision_number = p.revision_number
WHERE p.period_end > TIMESTAMPTZ '2015-01-01 00:00:00+01';

COMMENT ON VIEW entsoe.unavailability IS
    'Joined ENTSO-E outage metadata and availability periods keyed by m_rid and revision_number; periods already active at the 2015 warm-up boundary are retained.';

CREATE OR REPLACE VIEW entsoe.unavailability_latest AS
WITH latest_revisions AS (
    SELECT DISTINCT ON (m_rid)
        m_rid,
        revision_number,
        doc_type,
        created_at,
        doc_status,
        ts_start,
        ts_end,
        business_type,
        "MapCode",
        "MapTypeCode",
        "EIC",
        resource_eic,
        resource_name,
        resource_location,
        psr_type,
        gen_unit_eic,
        gen_unit_name,
        nominal_power_mw
    FROM entsoe.unavailability_metadata
    ORDER BY
        m_rid,
        revision_number DESC NULLS LAST,
        created_at DESC NULLS LAST,
        m_rid
), ranked_unavailability AS (
    SELECT
        m.m_rid,
        m.revision_number,
        m.created_at,
        m.doc_type,
        m.doc_status,
        m.business_type,
        m."MapCode",
        m."MapTypeCode",
        m."EIC",
        m.resource_eic,
        m.resource_name,
        m.resource_location,
        m.psr_type,
        m.gen_unit_eic,
        m.gen_unit_name,
        m.nominal_power_mw,
        p.available_mw,
        p.period_start,
        p.period_end,
        row_number() OVER (
            PARTITION BY m.resource_eic, p.period_start, p.period_end
            ORDER BY
                CASE
                    WHEN m.business_type = 'Unplanned outage'::text THEN 0
                    WHEN m.business_type = 'Planned maintenance'::text THEN 1
                    ELSE 2
                END,
                p.available_mw ASC NULLS LAST,
                m.created_at DESC NULLS LAST,
                m.m_rid
        ) AS row_num
    FROM latest_revisions m
    JOIN entsoe.unavailability_periods p
      ON m.m_rid = p.m_rid
     AND m.revision_number = p.revision_number
    WHERE p.period_end > TIMESTAMPTZ '2015-01-01 00:00:00+01'
)
SELECT
    m_rid,
    revision_number,
    created_at,
    doc_type,
    doc_status,
    business_type,
    "MapCode",
    "MapTypeCode",
    "EIC",
    resource_eic,
    resource_name,
    resource_location,
    psr_type,
    gen_unit_eic,
    gen_unit_name,
    nominal_power_mw,
    available_mw,
    period_start,
    period_end
FROM ranked_unavailability
WHERE row_num = 1;

COMMENT ON VIEW entsoe.unavailability_latest IS
    'Latest ENTSO-E outage revision per m_rid using integer revision_number ordering, joined to matching period rows.';

CREATE MATERIALIZED VIEW entsoe.unavailability_timeseries
TABLESPACE pg_default
AS
SELECT
    latest.m_rid,
    latest.created_at,
    ts.ts AS "timestamp",
    latest.doc_type,
    latest.business_type,
    latest.resource_name,
    latest.resource_eic,
    latest.nominal_power_mw,
    latest.available_mw
FROM entsoe.unavailability_latest AS latest
CROSS JOIN LATERAL (
    SELECT GREATEST(
        latest.period_start,
        TIMESTAMPTZ '2015-01-01 00:00:00+01'
    ) AS clipped_period_start
) AS clipped
CROSS JOIN LATERAL generate_series(
    date_bin(
        INTERVAL '15 minutes',
        clipped.clipped_period_start,
        TIMESTAMPTZ '1970-01-01 00:00:00+00'
    ),
    date_bin(
        INTERVAL '15 minutes',
        latest.period_end - INTERVAL '1 microsecond',
        TIMESTAMPTZ '1970-01-01 00:00:00+00'
    ),
    INTERVAL '15 minutes'
) ts(ts)
WHERE latest.period_end > clipped.clipped_period_start
WITH DATA;

CREATE INDEX IF NOT EXISTS unavailability_timeseries_resource_timestamp_idx
    ON entsoe.unavailability_timeseries (resource_eic, "timestamp");

COMMENT ON MATERIALIZED VIEW entsoe.unavailability_timeseries IS
    'Canonical UTC 15-minute outage-bucket time series expanded from latest ENTSO-E unavailability periods and clipped at the 2015 warm-up boundary. A bucket exists exactly when its half-open quarter-hour has positive overlap with the clipped event period, including off-grid starts/ends and short carried-in tails.';

CREATE MATERIALIZED VIEW entsoe.unavailability_timeseries_cleaned
TABLESPACE pg_default
AS
SELECT DISTINCT ON (resource_eic, "timestamp")
    m_rid,
    created_at,
    "timestamp",
    doc_type,
    business_type,
    resource_name,
    resource_eic,
    nominal_power_mw,
    available_mw
FROM entsoe.unavailability_timeseries
ORDER BY
    resource_eic,
    "timestamp",
    CASE
        WHEN business_type = 'Unplanned outage'::text THEN 0
        WHEN business_type = 'Planned maintenance'::text THEN 1
        ELSE 2
    END,
    available_mw ASC NULLS LAST,
    created_at DESC NULLS LAST,
    m_rid;

CREATE INDEX IF NOT EXISTS unavailability_timeseries_cleaned_resource_timestamp_idx
    ON entsoe.unavailability_timeseries_cleaned (resource_eic, "timestamp");

COMMENT ON MATERIALIZED VIEW entsoe.unavailability_timeseries_cleaned IS
    'Deduplicated 15-minute outage time series, prioritizing unplanned outages, stronger capacity reductions, and newer source documents.';
