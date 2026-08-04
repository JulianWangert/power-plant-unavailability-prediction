-- Dense outage-history warm-up grid preceding the observed 2016--2025 study.
-- Payload sources remain joined by analytics.timeseries at the same resource-hour grain.

CREATE OR REPLACE VIEW analytics.timeseries_history_warmup AS
WITH study_resources AS (
    SELECT DISTINCT
        matches.resource_eic
    FROM geo.evaluable_power_plant_gauge_station_matches AS matches
    WHERE matches.resource_eic IS NOT NULL
), bounds AS (
    SELECT
        TIMESTAMPTZ '2015-01-01 00:00:00+01' AS warmup_start,
        TIMESTAMPTZ '2016-01-01 00:00:00+01' AS study_start
)
SELECT
    resources.resource_eic,
    hours."timestamp"
FROM study_resources AS resources
CROSS JOIN bounds
CROSS JOIN LATERAL generate_series(
    bounds.warmup_start,
    bounds.study_start - INTERVAL '1 hour',
    INTERVAL '1 hour'
) AS hours("timestamp");

COMMENT ON VIEW analytics.timeseries_history_warmup IS
    'Dense 2015 resource-hour grid used only as pre-study outage-history support. analytics.timeseries joins source payloads onto these keys; final model views begin at 2016-01-01 Europe/Berlin.';

COMMENT ON COLUMN analytics.timeseries_history_warmup.resource_eic IS
    'Resource in the fixed evaluable power-plant cohort.';

COMMENT ON COLUMN analytics.timeseries_history_warmup."timestamp" IS
    'Hourly Europe/Berlin 2015 warm-up key stored as TIMESTAMPTZ.';
