-- Versioned manual decisions for the final SMARD model cohort.
-- Run only after bootstrap_smard_match_contract.sql and the Python matcher.
-- Fuzzy scores are proposal evidence, never acceptance decisions.

BEGIN;

CREATE TEMPORARY TABLE smard_review_decisions (
    geo_resource_eic text PRIMARY KEY,
    expected_geo_resource_name text NOT NULL,
    accepted_smard_kraftwerk_raw text,
    review_note text NOT NULL
) ON COMMIT DROP;

INSERT INTO smard_review_decisions (
    geo_resource_eic,
    expected_geo_resource_name,
    accepted_smard_kraftwerk_raw,
    review_note
)
VALUES
    -- Direct plant/site identities retained in the final paired SMARD cohort.
    ('11WD7BRAU5G-KW-N', 'GuD Dormagen', 'GuD_Dormagen', 'Same named Dormagen GuD site.'),
    ('11WD7LUDW2GA800M', 'GuD Ludwigshafen Mitte', 'GuD_Ludwigshafen_Mitte', 'Same named BASF Ludwigshafen Mitte site.'),
    ('11WD7LUDW5GSUEDE', 'GuD Ludwigshafen Süd', 'GuD_Ludwigshafen_S_d', 'Same named BASF Ludwigshafen Süd site; SMARD raw name uses its source spelling.'),
    ('11WD7NORF5G--KWG', 'Kraftwerk Lausward', 'Kraftwerk_Lausward', 'Same named Lausward site.'),
    ('11WD8ROST1C---P5', 'Kraftwerk Rostock', 'Kraftwerk_Rostock', 'Same named Rostock site.'),
    ('11WD4WALK5G----E', 'Kraftwerk Walheim', 'Kraftwerk_Walheim', 'Same named Walheim site.'),
    ('11WD4DAXLA-2S--6', 'Rheinhafen-Dampfkraftwerk Karlsruhe', 'Dampfkraftwerk_Rheinhafen', 'Karlsruhe Rheinhafen plant/site identity.'),
    ('11WD4DAXLA-S---T', 'Rheinhafen-Dampfkraftwerk Karlsruhe', 'Dampfkraftwerk_Rheinhafen', 'Karlsruhe Rheinhafen plant/site identity.'),
    ('11WD7EMSL-G-KW-T', 'Emsland', 'Kraftwerk_Emsland', 'Same named Emsland site.'),
    ('11W0-0000-0708-1', 'Herne', 'Kraftwerk_Herne', 'Same named Herne site; the SMARD series is plant-level context.'),
    ('11WD7HERN2S--KWU', 'Herne', 'Kraftwerk_Herne', 'Same named Herne site; the SMARD series is plant-level context.'),
    ('11WD2HUKW000298J', 'Huntorf', 'Kraftwerk_Huntorf', 'Same named Huntorf site.'),
    ('11WD2KIKW000301W', 'Kiel', 'K_stenkraftwerk_Kiel', 'Gemeinschaftskraftwerk Kiel identity; SMARD raw name uses its source spelling.'),
    ('11WD7NEUR-B-KW-B', 'Neurath', 'Kraftwerk_Neurath', 'Same named Neurath site.'),
    ('11WD7NIED-B-KW-5', 'Niederaußem', 'Kraftwerk_Niederaußem', 'Same named Niederaußem site.'),
    ('11WD8SCHK1L----O', 'Schkopau', 'Kraftwerk_Schkopau', 'Same named Schkopau site.'),
    ('11WD7SCHO-S--KWW', 'Scholven', 'Kraftwerk_Scholven', 'Same named Scholven site.'),
    ('11WD7WALS1S--KW0', 'Walsum', 'Kraftwerk_Walsum', 'Same named Walsum site.'),
    ('11WD7BEEC5XHAKW5', 'HAMBORN-KW', 'Kraftwerk_Hamborn', 'Same Duisburg-Hamborn plant/site identity.'),
    ('11WD4AL1KU1-S--E', 'HKW Altbach/Deizisau', 'Heizkraftwerk_Altbach_Deizisau', 'Same named Altbach/Deizisau site.'),
    ('11WD4HLBR1CS---A', 'HKW Heilbronn', 'Heizkraftwerk_Heilbronn', 'Same named Heilbronn site; the SMARD series is plant-level context.'),
    ('11WD4HLBR5CS---J', 'HKW Heilbronn', 'Heizkraftwerk_Heilbronn', 'Same named Heilbronn site; the SMARD series is plant-level context.'),
    ('11WD7FUEH5GMEKW7', 'HKW Merkenich', 'Heizkraftwerk_Merkenich', 'Same named Köln-Merkenich site.'),
    ('11WD7BOLA--KWNIK', 'HKW Niehl', 'Heizkraftwerk_Köln-Niehl', 'Same named Köln-Niehl site.'),
    ('11WD8REUW1C----4', 'HKW Reuter West', 'Heizkraftwerk_Reuter_West', 'Exact Berlin Reuter West plant identity.'),
    ('11WD8WED15C----Q', 'HKW Wedel', 'Heizkraftwerk_Wedel', 'Same named Wedel site.'),
    ('11WD8SCHW5X----D', 'Industriekraftwerk PCK', 'PCK_Schwedt', 'Same PCK Schwedt industrial plant/site identity.'),
    ('11WD7BEEC5XRUKWN', 'RUHRORT-KW', 'Kraftwerk_Ruhrort', 'Same Duisburg-Ruhrort plant/site identity.'),
    ('11WD2BMIT0002731', 'KW Mittelsbueren', 'Kraftwerk_Mittelsbüren', 'Same named Bremen-Mittelsbüren site.'),
    ('11WD2GKBB000334V', 'GKB Mittelsbueren', 'Kraftwerk_Mittelsbüren', 'Same named Bremen-Mittelsbüren site.'),
    ('11WD8LICH5G----1', 'HKW Lichterfelde', 'Kraftwerk_Lichterfelde', 'Same named Berlin-Lichterfelde site.'),
    ('11WD8KLIN5X----0', 'HKW Klingenberg', 'Kraftwerk_Klingenberg', 'Same named Berlin-Klingenberg site.'),
    ('11WD8TIEF5X----V', 'HKW Tiefstack', 'Kraftwerk_Tiefstack', 'Same named Hamburg-Tiefstack site.'),
    ('11WD7HUCK2G--KWR', 'Huckingen (HKM)', 'Kraftwerk_Huckingen', 'Same Hüttenwerke Krupp Mannesmann Duisburg-Huckingen site.'),

    -- Explicit corrections of fuzzy ties or misleading first proposals.
    ('11WD8MITT5G----0', 'HKW Mitte', 'Heizkraftwerk_Berlin_Mitte', 'Corrected by Berlin coordinates, operator, and plant name; Ludwigshafen Mitte is a false cross-city proposal.'),
    ('11WD7KWKN----KW1', 'Knapsack 1', 'Kraftwerk_Knapsack_I', 'Corrected to Statkraft Knapsack I in Hürth; München Süd is a false tie proposal.'),
    ('11WD7KWKN1GBL203', 'Knapsack 2', 'Kraftwerk_Knapsack_II', 'Corrected to Statkraft Knapsack II in Hürth; München Süd is a false tie proposal.'),
    ('11WD2HANN5C----0', 'GKW Hannover (GKH)', 'Gemeinschaftskraftwerk_Stöcken', 'GKH is Gemeinschaftskraftwerk Hannover-Stöcken at the matching Hannover coordinates.'),
    ('11WD2WILK000286V', 'Kraftwerk Wilhelmshaven', 'Kraftwerk_Onyx_Wilhelmshaven', 'The 726 MW resource is the Onyx Wilhelmshaven plant at the matching site.'),
    ('11WD2FFW-000203E', 'HKW West', 'Heizkraftwerk_West', 'Frankfurt coordinates and HKW West identity correct the false Reuter West tie.'),
    ('11WD7BISC5GKW23O', 'KW Mainz-Wiesbaden', 'Kraftwerk_Mainz', 'Kraftwerke Mainz-Wiesbaden resource and Mainz plant/site identity.'),

    -- Explicit rejections of score-only legacy assignments.
    ('11WD7ENSD2SKW1-4', 'Kraftwerk Ensdorf', NULL, 'Rejected: Lippendorf is a different plant in a different federal state.'),
    ('11WD7ENSD5SKW3-E', 'Ensdorf', NULL, 'Rejected: Lippendorf is a different plant in a different federal state.'),
    ('11WD7GKWE2S--KW8', 'GK-West', NULL, 'Rejected: the Voerde resource is not Berlin Reuter West and no verified SMARD source is available.'),
    ('11W0-0000-0667-M', 'GuD 40', NULL, 'Rejected: Dormagen is a false cross-city tie; the precise Ludwigshafen block-to-SMARD series is not verified.'),
    ('11W0-0000-0668-J', 'GuD 50', NULL, 'Rejected: Dormagen is a false cross-city tie; the precise Ludwigshafen block-to-SMARD series is not verified.'),
    ('11WD8REUT5X----M', 'HKW Reuter', NULL, 'Rejected: Reuter and Reuter West are distinct plants; no Reuter source series exists in the SMARD table.'),
    ('11WD2WBWK000317H', 'HKW West', NULL, 'Rejected: source location metadata conflict and the Reuter West proposal is cross-city.'),
    ('11WD2FARK000287K', 'Kraftwerk Farge', NULL, 'Rejected: Frechen-Wachtberg is a different plant and no Farge source series exists.'),
    ('11WD7VOER1S--KWG', 'Kraftwerk Voerde', NULL, 'Rejected: Frechen-Wachtberg is a different plant and no Voerde source series exists.'),
    ('11WD2WI1K000303F', 'Wilhelmshaven', NULL, 'Rejected: this 757 MW Uniper resource is not the separate Onyx Wilhelmshaven source plant.');

DO $validation$
DECLARE
    invalid_count bigint;
BEGIN
    IF (SELECT count(*) FROM smard_review_decisions) <> 51 THEN
        RAISE EXCEPTION
            'Expected exactly 51 versioned SMARD review decisions.';
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM smard_review_decisions decisions
    LEFT JOIN smard.power_plant_name_matches evidence
      ON evidence.geo_resource_eic = decisions.geo_resource_eic
    WHERE evidence.geo_resource_eic IS NULL
       OR evidence.geo_resource_name IS DISTINCT FROM decisions.expected_geo_resource_name
       OR evidence.proposed_smard_kraftwerk_raw IS NULL;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'SMARD curation has % missing, renamed, or proposal-free evidence rows.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM smard_review_decisions decisions
    WHERE decisions.accepted_smard_kraftwerk_raw IS NOT NULL
      AND NOT EXISTS (
            SELECT 1
            FROM smard.power_plant_blocks blocks
            WHERE blocks."Kraftwerk" = decisions.accepted_smard_kraftwerk_raw
      );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'SMARD curation references % accepted plants absent from the current raw source.',
            invalid_count;
    END IF;
END $validation$;

INSERT INTO smard.power_plant_name_match_reviews (
    geo_resource_eic,
    reviewed_proposed_smard_kraftwerk_raw,
    accepted_smard_kraftwerk_raw,
    is_accepted,
    reviewed_by,
    reviewed_at,
    review_note
)
SELECT
    decisions.geo_resource_eic,
    evidence.proposed_smard_kraftwerk_raw,
    decisions.accepted_smard_kraftwerk_raw,
    decisions.accepted_smard_kraftwerk_raw IS NOT NULL,
    'repository final SMARD audit 2026-07-14',
    TIMESTAMPTZ '2026-07-14 00:00:00+02',
    decisions.review_note
FROM smard_review_decisions decisions
JOIN smard.power_plant_name_matches evidence
  ON evidence.geo_resource_eic = decisions.geo_resource_eic
ON CONFLICT (geo_resource_eic) DO NOTHING;

DO $postbuild$
DECLARE
    invalid_count bigint;
    accepted_count bigint;
BEGIN
    SELECT count(*)
    INTO invalid_count
    FROM smard_review_decisions decisions
    JOIN smard.power_plant_name_matches evidence
      ON evidence.geo_resource_eic = decisions.geo_resource_eic
    LEFT JOIN smard.power_plant_name_match_reviews reviews
      ON reviews.geo_resource_eic = decisions.geo_resource_eic
    WHERE reviews.geo_resource_eic IS NULL
       OR reviews.reviewed_proposed_smard_kraftwerk_raw
            IS DISTINCT FROM evidence.proposed_smard_kraftwerk_raw
       OR reviews.accepted_smard_kraftwerk_raw
            IS DISTINCT FROM decisions.accepted_smard_kraftwerk_raw
       OR reviews.is_accepted
            IS DISTINCT FROM (decisions.accepted_smard_kraftwerk_raw IS NOT NULL);
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'SMARD curation conflicts with % persisted or stale manual decisions; review them explicitly.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO accepted_count
    FROM smard.accepted_power_plant_name_matches;
    IF accepted_count <> 41 THEN
        RAISE EXCEPTION
            'Expected exactly 41 current manually accepted SMARD resources, found %.',
            accepted_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM smard_review_decisions decisions
    LEFT JOIN smard.accepted_power_plant_name_matches accepted
      ON accepted.geo_resource_eic = decisions.geo_resource_eic
     AND accepted.smard_kraftwerk_raw
            = decisions.accepted_smard_kraftwerk_raw
    WHERE decisions.accepted_smard_kraftwerk_raw IS NOT NULL
      AND accepted.geo_resource_eic IS NULL;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'SMARD accepted view omits % versioned accepted decisions.',
            invalid_count;
    END IF;

    IF EXISTS (
        SELECT 1
        FROM smard_review_decisions decisions
        JOIN smard.accepted_power_plant_name_matches accepted
          ON accepted.geo_resource_eic = decisions.geo_resource_eic
        WHERE decisions.accepted_smard_kraftwerk_raw IS NULL
    ) THEN
        RAISE EXCEPTION
            'SMARD accepted view contains an explicitly rejected legacy assignment.';
    END IF;
END $postbuild$;

COMMIT;
