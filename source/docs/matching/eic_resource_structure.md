# EIC Resource Structure Analysis

The outage model predicts at the fixed `(resource_eic, timestamp)` grain. A
`resource_eic` is the ENTSO-E resource identity used for model rows and targets;
it is not guaranteed to identify one physical generation block or one complete
power-plant site. The resource-to-unit relation must therefore be analyzed as a
graph rather than assumed to be a one-to-one hierarchy.

Run the reproducible analysis from the repository root:

```powershell
python -m exploratory_data_analysis.model_inputs.resource_identity
```

The command validates the adjacent model-data manifest and both physical
`known_at_t` Parquets before reading them. It uses bounded Arrow batches and
does not rebuild or refresh a database view.

## Cohort and identity sources

The physical Parquets define the populations actually supplied to training:

- `known_at_t.parquet` supplies the baseline `resource_eic` cohort and its
  exported static coordinates, plant type, and state.
- `known_at_t_smard.parquet` supplies the final complete-SMARD cohort and its
  non-feature `resource_group_id` mapping.

The workflow enriches those fixed cohorts read-only from these documented
relations:

- `entsoe.unavailability_metadata` supplies the full resource-to-generation-
  unit graph. The newest row for each `m_rid` is selected by integer
  `revision_number`, with `created_at` only as the deterministic tie-breaker.
- `geo.evaluable_power_plant_gauge_station_matches` supplies the representative
  resource label, verifies the coordinates and station assignment exported to
  Parquet, and propagates the canonical OPSD identity and capacity fields from
  `geo.resource_locations`.
- `geo.resource_locations` is the one-row-per-resource source of canonical
  location provenance, OPSD match level and EIC, positive 2016 static capacity,
  capacity provenance, and explicit missingness. There is no separate static-
  capacity materialization.
- `smard.accepted_power_plant_name_matches` verifies that every final Parquet
  group still agrees with its manually reviewed accepted mapping.
- `smard.power_plant_blocks` supplies the source-wide block catalogue for each
  final SMARD plant group. It does not prove that every listed block supplied a
  non-null value to every complete model hour.

All enrichment queries run inside one repeatable-read, read-only PostgreSQL
snapshot. The Parquet cohort and database enrichment are not jointly
versioned: the output metadata records the model-data batch, database snapshot,
row counts, column names, and content hashes of all loaded enrichment frames.
This makes the exact analysis inputs identifiable without implying that the
current database state was part of the Parquet export batch.

## Separate transformation layers

### ENTSO-E resource and generation-unit graph

After selecting the latest revision of every outage document, duplicate
`(resource_eic, gen_unit_eic)` associations are removed. Unit EICs and their
names are descriptive metadata and support the strict OPSD block fallback.
They do not create separate model rows or targets. A unit EIC linked to more
than one resource remains visible as a shared graph node instead of being
silently assigned to one parent.

### OPSD enrichment

A direct OPSD plant EIC has priority. Positive OPSD rows active in the fixed
2016 baseline are summed by plant EIC. Only when no direct plant identity exists
may exactly one latest ENTSO-E `gen_unit_eic` bridge to an OPSD block, and that
block EIC must identify exactly one OPSD row globally. The resulting identity
is reduced to one static capacity and lifecycle context per `resource_eic` in
`geo.resource_locations` and carried unchanged through the evaluable station
mapping. The strict block fallback never acts as a coordinate fallback.

### SMARD generation

The database first sums non-null SMARD blocks per power plant and absolute UTC
quarter-hour. Only groups with four complete quarters are averaged to one
plant-hour value. This plant-level value is repeated as context on each
accepted resource EIC; it is neither divided among units nor interpreted as a
measured unit-level value. The plant name is carried as the non-feature
`resource_group_id` so resources sharing the same series remain in one
resource-split partition. The separate `smard_catalog_block_count` and
`smard_catalog_blocks` fields describe the source-wide block catalogue only;
they are not contribution flags for the final complete model hours.

### Exact recorded coordinates

The EDA groups resources only when the exported non-null `lat` and `lon` values
are exactly equal. These groups are a descriptive co-location proxy, not a
verified physical-site identifier. Coordinates may be rounded or
source-dependent: equality does not prove one site, and small differences do
not prove separate sites. This diagnostic does not change model rows, targets,
features, or partitions.

## Generated outputs

Outputs are written below
`outputs/exploratory_data_analysis/model_inputs/resource_identity/`:

- `intermediates/resource_identity_mapping.csv`: one row per final baseline
  resource for detailed follow-up analyses;
- `intermediates/resource_gen_unit_edges.csv`: the complete many-to-many EIC
  graph;
- distribution and group-summary CSVs for units, coordinates, OPSD, and SMARD
  below `tables/`;
- selected Neurath, Ensdorf, Rheinhafen, and Knapsack examples;
- PNG and vector-PDF files below `figures/`;
- `metadata/analysis_metadata.json` with batch and database provenance;
- `reports/resource_identity_summary.md` with computed thesis-ready wording;
- `manifest.json` with the deterministic generated-file inventory.

The output tables separate the 70-resource baseline population from the
smaller complete-SMARD population. Exact-coordinate counts and SMARD-group
counts must not be presented as nested levels of one universal plant hierarchy.
