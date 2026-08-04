# Name and Metadata Matching

| Property | Value |
|---|---|
| Document status | Maintained methods and system documentation |
| Language | English |
| Scope | ENTSO-E resource linkage to MaStR and SMARD, canonical location resolution, and the resulting downstream data contract |
| Quantitative reference | PostgreSQL catalog generated on 23 July 2026 at 17:57 UTC; grouped MaStR decision audit dated 18 July 2026 |

## 1. Purpose and scope

This document specifies how the project links power-plant records that do not
share one universal identifier. It records the implemented algorithms, release
rules, database boundaries, audit evidence, downstream effects, and limitations
needed to reproduce and assess the matching procedure.

The document covers four distinct paths:

1. exact ENTSO-E-to-OPSD identifier matching;
2. heuristic ENTSO-E-to-MaStR unit matching;
3. manually released resource-to-SMARD plant matching; and
4. reviewed consolidation of coordinate candidates.

The matching procedures are record-linkage mechanisms. They establish links
for defined analytical purposes; they do not prove that identifiers from
different source systems represent the same physical object at the same level
of aggregation.

Operational commands are maintained separately in the
[workflow reference](../workflow_reference.md). Database join paths and object
ownership are maintained in the
[table-relationship contract](../database/table_relationship.md).

## 2. Identity model and architecture

### 2.1 Source-specific identity levels

| Source level | Typical key | Interpretation in this project |
|---|---|---|
| ENTSO-E resource | `resource_eic` | Reported unavailability resource; not necessarily one physical generating unit |
| OPSD plant | `eic_code_plant` | Plant identity used for exact identity, coordinate candidates, and plant-level capacity |
| OPSD block | `eic_code_block` | Individual block; permitted only as a restricted identity/capacity fallback |
| MaStR unit | `mastr_einheit_id` | Registered generation unit with location, fuel, capacity, and lifecycle metadata |
| SMARD plant | raw `Kraftwerk` name | Plant-name grouping used in published generation time series |

A resource, plant, block, and registered unit are therefore not interchangeable
objects. The detailed identifier analysis is available in
[EIC resource structure](eic_resource_structure.md).

### 2.2 Matching paths

| Path | Evidence | Release rule | Analytical purpose |
|---|---|---|---|
| ENTSO-E → OPSD | Exact plant EIC; restricted exact block-EIC fallback for identity only | Deterministic; coordinate ambiguity remains subject to location resolution | OPSD identity, coordinate candidates, static capacity, lifecycle fallback |
| ENTSO-E → MaStR | Normalized names, `WRatio`, and three context signals | Automatic under the fixed score-plus-context rule | Coordinate fallback and preferred lifecycle metadata |
| Resource → SMARD | Normalized names, best match, runner-up, and ambiguity diagnostics | Every active mapping requires a current proposal-bound manual review | Plant-level generation context and grouping |
| Manual coordinate workbook | Curated `resource_eic` with coordinates and evidence URLs | Imported as a candidate; ambiguity still uses the location-review contract | Coordinate coverage for unresolved resources |

The decisive architectural distinction is between **evidence** and an **active
mapping**. A proposal remains visible for auditing even if it is not released
for downstream use.

![Consolidated power-plant identity and metadata matching contract](metadata_matching_flow.svg)

[Open the matching contract at full size](metadata_matching_flow.svg)

## 3. Shared name-processing method

### 3.1 Normalization

Both name matchers reduce superficial spelling differences before comparison:

1. missing values become an empty string;
2. text is trimmed and converted to lowercase;
3. German characters are transliterated (`ä → ae`, `ö → oe`, `ü → ue`,
   `ß → ss`);
4. remaining combining accents are removed using Unicode NFKD;
5. every character except `a-z`, `0-9`, and whitespace becomes a space; and
6. repeated whitespace is collapsed.

The SMARD matcher additionally replaces underscores with spaces before the
shared character normalization. The MaStR matcher removes underscores through
the general non-alphanumeric replacement.

Example:

```text
Kraftwerk Köln-Niehl_2
          ↓
kraftwerk koeln niehl 2
```

General plant terms are not removed from the names being matched. Stop words
are used only by the MaStR location-context signal described below.

### 3.2 Similarity measure

Both matchers use `rapidfuzz.fuzz.WRatio`. The result ranges from 0 to 100 and
combines several string comparisons that are comparatively robust to word
order, additional terms, and partial overlap.

`WRatio` is not a calibrated probability. A score of 90 means high textual
similarity under this scorer; it does not mean a 90 percent probability of a
correct identity. No labelled random validation sample is available from which
precision, recall, or an empirical error probability could be estimated.

## 4. ENTSO-E-to-MaStR unit matching

The MaStR procedure is implemented in
[`build_mastr_name_matches.py`](../../src/data_pipelines/postgres/matching/build_mastr_name_matches.py).
It writes proposals and active mappings to `geo.mastr_name_matches`.

### 4.1 Input population

The left-hand input is the complete `entsoe.allocated_eic_codes` table, not the
later 96-resource outage cohort. For each allocated EIC, the matcher uses:

- `long_Names.name`;
- `display_Names.name`; and
- the most recent available `resource_location`, `psr_type`, and
  `nominal_power_mw` from `entsoe.unavailability_metadata`.

The outage context is selected per `resource_eic` by
`ts_start DESC NULLS LAST`, followed by `created_at DESC NULLS LAST`. Fully
equal timestamps have no additional domain-specific tie-break. The context
query is not restricted to one PSR type.

The right-hand input is the complete `geo.mastr_units` table. Relevant fields
include the unit name and identifier, location components, energy carrier,
primary fuel, net/gross capacity, coordinates, and lifecycle dates.

### 4.2 Candidate generation

Long and display names are normalized and searched independently against every
distinct normalized MaStR display name:

```text
normalized long name    ── WRatio ──► best normalized MaStR name
normalized display name ── WRatio ──► best normalized MaStR name
```

The higher-scoring result wins. An exact score tie is resolved in favour of the
long name. Both component scores and the selected ENTSO-E source column are
stored.

The MaStR search has no geographic blocking, no runner-up score, no score
margin, and no learned combination of name and metadata. After one normalized
name wins, every raw MaStR unit with exactly that normalized name becomes a
candidate.

Consequently, `candidate_count` is the number of raw MaStR units behind the
winning normalized name. It is not the number of similar fuzzy alternatives.

### 4.3 Context signals

Each raw unit behind the winning name receives three ternary signals:

- `true`: available context corroborates the unit;
- `false`: available context conflicts with the unit; or
- `NULL`: the comparison is unavailable or not informative.

#### Location

The ENTSO-E side combines resource location, long name, and display name. The
MaStR side combines postcode, city, municipality, district, and federal state.
After normalization, MaStR location tokens shorter than four characters and a
fixed set of stop words are ignored.

At least one shared token yields `location_consistent = true`. No overlap or
insufficient information yields `NULL`. The current location signal cannot be
`false`; it can corroborate but cannot create a conflict.

#### Fuel

The ENTSO-E PSR type is mapped to fixed expected terms for lignite,
coal-derived gas, natural gas, hard coal, oil, and waste. These terms are
compared with the MaStR energy carrier and primary fuel.

- expected term present: `fuel_consistent = true`;
- usable values present without an expected term: `false`;
- unsupported PSR type or missing MaStR value: `NULL`.

#### Capacity

MaStR net capacity is used first; gross capacity is used only when net capacity
is missing. The MaStR value is converted from kW to MW. For an available,
positive ENTSO-E reference value:

```text
absolute_difference = |MaStR_MW - ENTSO-E_MW|
difference_ratio     = absolute_difference / ENTSO-E_MW
```

The signal is `true` when either

```text
absolute_difference <= 25 MW
OR
difference_ratio <= 0.25
```

and `false` otherwise. It is `NULL` when the ENTSO-E reference is absent or not
positive, or when MaStR capacity is missing. A present MaStR value at or below
zero is still compared and will normally produce a conflict. Gross capacity
does not replace a present zero net value.

### 4.4 Ranking and activation

For each raw candidate:

```text
corroboration_count = number of signals equal to true
conflict_count      = number of signals equal to false
```

Candidates are ranked deterministically by the ascending tuple

```text
(-corroboration_count,
 conflict_count,
 capacity_difference_ratio or infinity,
 mastr_einheit_id)
```

The default minimum name score is 80. The complete release rule is:

| Situation | Active mapping? | `decision_reason` |
|---|---:|---|
| No name candidate | no | `no_name_candidate` |
| Best name score below 80 | no | `name_score_below_threshold` |
| One raw unit and no known conflict | yes | `unique_name_without_context_conflict` |
| One raw unit and at least one conflict | no | `unique_name_conflicts_with_source_context` |
| Multiple units; exactly one has corroboration without conflict and ranks first | yes | `ambiguous_name_resolved_by_context` |
| Any other multi-unit result | no | `ambiguous_name_requires_manual_review` |

A unique candidate therefore does not require positive context evidence. It is
released when the score reaches 80 and no available fuel or capacity signal
conflicts. This behaviour must be reported as a property of the implemented
heuristic, not as proof of identity.

### 4.5 Persisted contract

| Field group | Meaning |
|---|---|
| `proposed_mastr_*` | Highest-ranked proposal, including rejected proposals |
| `mastr_*` | Active mapping, populated only after the complete rule passes |
| `accepted_by_policy` | Complete score, ambiguity, and context decision |
| `requires_manual_review` | True when the proposal was not activated |

Downstream joins must use the active `mastr_einheit_id`, never
`proposed_mastr_einheit_id`. MaStR currently has no persisted manual-review
table analogous to the SMARD review table; unresolved proposals remain
inactive.

## 5. Resource-to-SMARD plant matching

Automatic evidence is produced by
[`build_smard_name_matches.py`](../../src/data_pipelines/postgres/matching/build_smard_name_matches.py).
The database-owned evidence and review contract is defined in
[`bootstrap_smard_match_contract.sql`](../../src/data_pipelines/postgres/matching/bootstrap_smard_match_contract.sql),
and version-controlled decisions are maintained in
[`curate_smard_power_plant_name_matches.sql`](../../src/data_pipelines/postgres/matching/curate_smard_power_plant_name_matches.sql).

### 5.1 Inputs and proposal evidence

The left-hand input contains named resources from
`geo.evaluable_power_plant_gauge_station_matches`. The right-hand input contains
distinct raw `Kraftwerk` names exposed by `smard.power_plant_blocks`.

Every resource name is compared globally with distinct normalized SMARD plant
names. The evidence table stores:

- the best normalized plant name and score;
- the second-best different normalized name and score;
- `score_margin = match_score - runner_up_score`;
- one deterministic raw spelling behind the winner; and
- `candidate_count`, the number of raw spellings behind the winning normalized
  name.

The margin and candidate count diagnose different uncertainties:

```text
candidate_count  -> duplication behind the winning normalized name
score_margin     -> separation from the next normalized name
```

### 5.2 Database diagnostics

Python writes the first nine evidence columns. PostgreSQL generates:

```text
score_margin
name_is_ambiguous
accepted_by_policy
requires_manual_review
```

The diagnostic policy is:

```text
name_is_ambiguous =
    candidate_count != 1
    OR (runner-up exists AND score_margin < 5)

accepted_by_policy =
    proposal exists
    AND match_score >= 90
    AND candidate_count == 1
    AND (runner-up is absent OR score_margin >= 5)

requires_manual_review = true
```

`accepted_by_policy` is deliberately diagnostic. It never activates a mapping;
even a score of 100 requires manual review.

### 5.3 Proposal-bound manual review

`smard.power_plant_name_match_reviews` stores one current decision per EIC
resource. Each decision records:

- the resource EIC;
- the exact automatically proposed raw name that was reviewed;
- an accepted raw plant name or `NULL` for rejection;
- reviewer, timestamp, and rationale.

An acceptance may confirm the proposal or explicitly select a different source
plant. The curated SQL verifies that an accepted name exists in the current
SMARD source. The table itself does not impose that check as a foreign key, so
curation and audits remain necessary after source changes.

The accepted view joins a review to evidence on both the EIC and exact proposal
text:

```text
current proposed_smard_kraftwerk_raw
=
reviewed_proposed_smard_kraftwerk_raw
```

The reviewed proposal acts as a proposal fingerprint. If the matcher later
changes its proposal, the old review remains stored but no longer releases a
mapping. This fail-closed rule prevents a decision from silently transferring
to a different candidate.

For an accepted correction, `match_score` still describes the automatic
proposal, not the manually selected replacement.

### 5.4 Hourly generation bridge

[`mv_smard_generation_by_resource_hour.sql`](../../src/data_pipelines/postgres/model_views/mv_smard_generation_by_resource_hour.sql)
consumes only `smard.accepted_power_plant_name_matches` and intersects those
matches with the current evaluable Geo cohort.

For each raw plant and quarter-hour, all non-null block values are summed:

```text
plant_quarter(q) = sum of non-null block MW for the plant at q
```

An hourly value is emitted only when four distinct quarter-hour timestamps are
present:

```text
plant_hour(t) = mean of the four plant_quarter values in [t-1h, t)
```

Timestamp `t` is the hour end. Multiple EIC resources mapped to one plant
receive the same plant-level value. The value is not allocated to individual
EIC units.

## 6. Canonical location and resource contract

Name matching feeds the location contract but does not replace it. The
repository-owned Geo design consists of one review table, three views, and two
station materializations:

| Kind | Relation | Responsibility |
|---|---|---|
| Table | `geo.resource_location_reviews` | Versioned human decisions for ambiguous source candidates |
| View | `geo.resource_location_candidates` | Manual, accepted-MaStR, and OPSD coordinate candidates with provenance and validity |
| View | `geo.resource_location_resolutions` | One deterministic, fail-closed resolution per resource and source |
| View | `geo.resource_locations` | One canonical row per scoped resource with location, OPSD identity, and positive 2016 capacity |
| Materialized view | `geo.power_plant_gauge_station_matches` | Exact nearest sufficiently covered station, with stable tie-breaks |
| Materialized view | `geo.evaluable_power_plant_gauge_station_matches` | Assignments with `distance_to_station_km < 30` |

Coordinate-source priority is explicit:

```text
manual > accepted MaStR > OPSD
```

One distinct valid coordinate resolves automatically. Multiple coordinates
require the latest accepted review to select an exact current candidate. An
invalid coordinate, missing review, or stale review remains unresolved. An
unresolved higher-priority source blocks fallback to a lower-priority source.

Exact OPSD EIC equality establishes a candidate identity but does not guarantee
one coordinate. Six outage-relevant plant EICs in the reviewed state have two
distinct OPSD coordinate pairs and therefore have versioned decisions.

### 6.1 Reviewed HKW West case

HKW West is the material ambiguity case. The accepted OPSD candidate is
`(52.442230, 10.764540)` in Wolfsburg. Public MaStR records place
[block 1, EIC `11WD2WBW1000039N`](https://www.marktstammdatenregister.de/MaStR/Einheit/Detail/IndexOeffentlich/2227891)
and
[block 2, EIC `11WD2WBW2000040U`](https://www.marktstammdatenregister.de/MaStR/Einheit/Detail/IndexOeffentlich/2237383)
in Wolfsburg, while the
[operator identifies both coal blocks as part of the Wolfsburg-West plant](https://www.volkswagen-group.com/de/pressemitteilungen/volkswagen-ag-stellt-heizkraftwerk-west-auf-erdgas-um-16148).
The versioned review retains these sources and fails if the selected coordinate
is no longer a current OPSD candidate.

Stations are ranked by exact Haversine distance and then by station number and
UUID. The reviewed Wolfsburg location causes HKW West to leave the strict
30-km cohort, while KW Mehrum enters at approximately 29.357 km. A separate
validated water-archive refresh subsequently reduced the current cohort to 70
resources because two replacement stations lie beyond 30 km.

## 7. Downstream data semantics

The central materialization has grain

```text
(resource_eic, timestamp)
```

Matching affects downstream data through distinct paths:

| Changed contract element | Possible downstream effect |
|---|---|
| Coordinate | Different gauge station, distance, weather provenance, or exclusion above 30 km |
| Active MaStR unit | Different coordinates and preferred lifecycle dates |
| OPSD plant/block identity | Different static capacity and lifecycle fallback |
| Accepted SMARD plant | Different plant-generation series and split group |
| Stale SMARD review | Resource disappears from the SMARD bridge until re-reviewed |

`analytics.timeseries` uses accepted MaStR lifecycle dates first and otherwise
the canonical OPSD plant/block identity. Static capacity comes only from the
canonical OPSD-backed 2016 contract; an outage document does not replace it.

SMARD-enhanced model views add exactly ten generation predictors. The accepted
plant name is retained as non-feature `resource_group_id`, ensuring that EIC
resources sharing one plant remain in the same resource partition. The paired
baseline is a feature projection of the same physical SMARD-cohort data, so
paired comparisons use identical rows and grouping metadata.

## 8. Quality assurance and change control

### 8.1 Enforced properties

The implementation and regression tests enforce the following properties:

- deterministic normalization, score selection, candidate ranking, and tie
  resolution for fixed inputs;
- preservation of MaStR proposals even when activation fails;
- SQL-owned SMARD diagnostics and a mandatory current manual review;
- invalidation of an SMARD review when the proposal changes;
- coordinate-source priority and fail-closed ambiguity handling;
- exact review-to-current-candidate equality;
- exact Haversine station ranking with stable station keys;
- complete four-quarter SMARD hours; and
- use of the accepted SMARD view as the only source for the plant-hour bridge.

### 8.2 Rebuild boundary

A documentation-only correction does not change data or require model
retraining. A substantive change requires a coordinated rebuild when it alters
an active mapping, coordinate, station, cohort row, lifecycle value, capacity,
SMARD series, predictor, or `resource_group_id`.

Such a change requires, in dependency order:

1. regeneration and review of affected matching evidence;
2. refresh of coordinate, lifecycle, capacity, and SMARD relations;
3. refresh of location-dependent source data where required;
4. rebuild and export of dependent time-series/model relations; and
5. retraining and re-evaluation of affected models.

Method documentation and reported results must refer to the same rebuilt data
state.

## 9. Audit snapshot

Snapshot dates are stated explicitly because generated evidence, reviews, and
materialized downstream relations have different refresh lifecycles.

### 9.1 MaStR decision audit, 18 July 2026

| Result | Rows |
|---|---:|
| Active under the implemented rule | 707 |
| Inactive / `requires_manual_review` | 388 |
| **Total proposals** | **1,095** |

| Decision reason | Rows |
|---|---:|
| Unique name without known context conflict | 706 |
| Ambiguity resolved by context | 1 |
| Ambiguous name requiring review | 295 |
| Unique name with context conflict | 85 |
| Name below minimum score | 8 |

Of the 1,095 proposals, 797 have one raw unit behind the winning normalized
name and 298 belong to duplicate-name groups. Of the 707 active mappings, 606
have no positive context signal and 101 have at least one. These counts describe
the implemented release rule, not independently verified factual accuracy.

Within the 96-resource outage scope, ten active MaStR mappings are present and
three are used as coordinate fallbacks. Those three fallbacks—Datteln 4, GuD
Herne, and Bexbach—have positive location, fuel, and capacity signals, with name
scores of 95, 100, and 100. The evidence profile of this analytical subset must
not be inferred from the global 1,095-row table.

### 9.2 PostgreSQL catalog snapshot, 23 July 2026 at 17:57 UTC

| Relation or state | Rows |
|---|---:|
| `geo.resource_locations` | 96 |
| `geo.evaluable_power_plant_gauge_station_matches` | 70 |
| `smard.power_plant_name_matches` | 71 |
| `smard.power_plant_name_match_reviews` | 51 |
| `smard.accepted_power_plant_name_matches` | 41 |
| `analytics.smard_generation_by_resource_hour` | 3,260,568 |
| `analytics.timeseries` | 6,750,240 |

The 71-row SMARD evidence table preserves the proposal population from its
reviewed matcher run, whereas the current evaluable Geo relation contains 70
resources after the water-archive validation. This is not interpreted as a
70-resource rematch. The downstream bridge explicitly intersects current
accepted reviews with the current Geo cohort. Any deliberate rerun of the SMARD
matcher replaces the evidence population and must be followed by the review and
staleness audits.

## 10. Limitations and reporting conventions

The following limitations apply:

- `WRatio` thresholds are heuristic and uncalibrated;
- no labelled random sample with reported precision, recall, or error rate is
  available;
- the MaStR procedure does not retain a runner-up after name selection;
- a unique MaStR name can become active without positive context evidence;
- the MaStR location signal cannot produce a conflict;
- manual decisions have no reported inter-rater reliability; and
- SMARD represents plant-level context, not generation allocated to an
  ENTSO-E unit.

Accordingly, the audit statement

```text
707 mappings were activated under the implemented score-plus-context rule.
```

is supported, whereas

```text
707 plants were identified correctly.
```

is not supported without external ground-truth validation. Likewise, a SMARD
mapping is described as manually reviewed and released for the current
proposal, not as proven ground truth.

## 11. Authoritative implementation and verification sources

| Contract | Authoritative source |
|---|---|
| MaStR normalization, context, ranking, and activation | [`build_mastr_name_matches.py`](../../src/data_pipelines/postgres/matching/build_mastr_name_matches.py) |
| SMARD best match and runner-up evidence | [`build_smard_name_matches.py`](../../src/data_pipelines/postgres/matching/build_smard_name_matches.py) |
| SMARD evidence, review table, and accepted view | [`bootstrap_smard_match_contract.sql`](../../src/data_pipelines/postgres/matching/bootstrap_smard_match_contract.sql) |
| Version-controlled SMARD decisions | [`curate_smard_power_plant_name_matches.sql`](../../src/data_pipelines/postgres/matching/curate_smard_power_plant_name_matches.sql) |
| SMARD quarter-hour to plant-hour bridge | [`mv_smard_generation_by_resource_hour.sql`](../../src/data_pipelines/postgres/model_views/mv_smard_generation_by_resource_hour.sql) |
| Canonical location, identity, capacity, and station contract | [`rebuild_geo_location_views.sql`](../../src/data_pipelines/postgres/matching/rebuild_geo_location_views.sql) |
| Manual coordinate import | [`manual_matching/import.py`](../../src/data_pipelines/manual_matching/import.py) |
| Join paths and downstream semantics | [`table_relationship.md`](../database/table_relationship.md) |
| Object definitions, columns, and snapshot counts | [`postgres_objects_catalog.md`](../database/postgres_objects_catalog.md) |
| Rebuild and refresh commands | [`workflow_reference.md`](../workflow_reference.md) |
| Consolidated matching figure | [`metadata_matching_flow.svg`](metadata_matching_flow.svg) |

Relevant executable contracts include:

- [`test_source_regressions.py`](../../tests/data_pipelines/test_source_regressions.py);
- [`test_smard_match_review_contract.py`](../../tests/data_pipelines/postgres/test_smard_match_review_contract.py);
- [`test_smard_generation_bridge_contract.py`](../../tests/data_pipelines/postgres/test_smard_generation_bridge_contract.py);
- [`test_geo_location_contract.py`](../../tests/data_pipelines/postgres/test_geo_location_contract.py);
- [`test_manual_matching_import.py`](../../tests/data_pipelines/manual_matching/test_manual_matching_import.py); and
- [`test_metadata_matching_flow.py`](../../tests/docs/test_metadata_matching_flow.py).
