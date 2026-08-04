from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path

import pandas as pd
import pytest

from exploratory_data_analysis.model_inputs import resource_identity
from exploratory_data_analysis.output_contract import EdaOutputLayout
from exploratory_data_analysis.model_inputs.resource_identity import (
    EicStructureAnalysis,
    _dataframe_content_sha256,
    analyze_eic_structure,
    write_analysis_outputs,
)


NEURATH = "11WD7NEUR-B-KW-B"
ENSDORF_1 = "11WD7ENSD2SKW1-4"
ENSDORF_2 = "11WD7ENSD5SKW3-E"
RHEINHAFEN_1 = "11WD4DAXLA-2S--6"
RHEINHAFEN_2 = "11WD4DAXLA-S---T"
KNAPSACK_1 = "11WD7KWKN----KW1"
KNAPSACK_2 = "11WD7KWKN1GBL203"
NO_UNIT = "11WZ00000000000A"
RESOURCES = (
    NEURATH,
    ENSDORF_1,
    ENSDORF_2,
    RHEINHAFEN_1,
    RHEINHAFEN_2,
    KNAPSACK_1,
    KNAPSACK_2,
    NO_UNIT,
)


def _unit_eic(index: int) -> str:
    return f"11WUNIT{index:09d}"


def _synthetic_inputs() -> dict[str, pd.DataFrame]:
    coordinates = {
        NEURATH: (1.0, 1.0),
        ENSDORF_1: (2.0, 2.0),
        ENSDORF_2: (2.0, 2.0),
        RHEINHAFEN_1: (3.0, 3.0),
        RHEINHAFEN_2: (3.0, 3.0),
        KNAPSACK_1: (4.0, 4.0),
        KNAPSACK_2: (4.0, 4.0),
        NO_UNIT: (None, None),
    }
    baseline_resources = pd.DataFrame(
        [
            {
                "resource_eic": resource,
                "lat": coordinates[resource][0],
                "lon": coordinates[resource][1],
                "psr_type": "Fossil Gas",
                "state": "Test State",
                "source_row_count": 10,
            }
            for resource in RESOURCES
        ]
    )
    resource_metadata = pd.DataFrame(
        [
            {
                "resource_eic": resource,
                "map_code": "DE",
                "map_type_code": "BZN",
                "area_eic": "10Y1001A1001A83F",
                "resource_name": f"Resource {index}",
                "resource_location": f"Location {index}",
                "psr_type": "Fossil Gas",
                "lat": coordinates[resource][0],
                "lon": coordinates[resource][1],
                "name_bnetza": f"BNetzA {index}",
                "city": f"City {index}",
                "state": "Test State",
                "eic_code_plant": resource,
            }
            for index, resource in enumerate(RESOURCES, 1)
        ]
    )

    unit_counts = {
        NEURATH: 7,
        ENSDORF_1: 1,
        ENSDORF_2: 1,
        RHEINHAFEN_1: 1,
        RHEINHAFEN_2: 2,
        KNAPSACK_1: 1,
        KNAPSACK_2: 1,
        NO_UNIT: 0,
    }
    latest_rows: list[dict[str, object]] = []
    unit_index = 1
    for resource_index, resource in enumerate(RESOURCES, 1):
        count = unit_counts[resource]
        if count == 0:
            latest_rows.append(
                {
                    "m_rid": f"doc-{resource_index}-0",
                    "resource_eic": resource,
                    "resource_name": f"Resource {resource_index}",
                    "resource_location": f"Location {resource_index}",
                    "psr_type": "Fossil Gas",
                    "gen_unit_eic": pd.NA,
                    "gen_unit_name": pd.NA,
                }
            )
            continue
        for local_index in range(1, count + 1):
            latest_rows.append(
                {
                    "m_rid": f"doc-{resource_index}-{local_index}",
                    "resource_eic": resource,
                    "resource_name": f"Resource {resource_index}",
                    "resource_location": f"Location {resource_index}",
                    "psr_type": "Fossil Gas",
                    "gen_unit_eic": _unit_eic(unit_index),
                    "gen_unit_name": f"Unit {unit_index}",
                }
            )
            unit_index += 1
    latest_metadata = pd.DataFrame(latest_rows)

    smard_groups = {
        NEURATH: "Kraftwerk_Neurath",
        RHEINHAFEN_1: "Dampfkraftwerk_Rheinhafen",
        RHEINHAFEN_2: "Dampfkraftwerk_Rheinhafen",
        KNAPSACK_1: "Kraftwerk_Knapsack_I",
        KNAPSACK_2: "Kraftwerk_Knapsack_II",
    }
    smard_resources = pd.DataFrame(
        [
            {
                "resource_eic": resource,
                "resource_group_id": group,
                "source_row_count": 5,
            }
            for resource, group in smard_groups.items()
        ]
    )
    accepted_smard_matches = pd.DataFrame(
        [
            {
                "resource_eic": resource,
                "accepted_smard_group_id": group,
                "match_was_overridden": False,
                "review_note": "synthetic",
            }
            for resource, group in smard_groups.items()
        ]
    )

    match_levels = {
        NEURATH: "plant",
        ENSDORF_1: "plant",
        ENSDORF_2: "plant",
        RHEINHAFEN_1: "plant",
        RHEINHAFEN_2: "plant",
        KNAPSACK_1: "block",
        KNAPSACK_2: None,
        NO_UNIT: None,
    }
    capacities = {
        NEURATH: 300.0,
        ENSDORF_1: 100.0,
        ENSDORF_2: 100.0,
        RHEINHAFEN_1: 100.0,
        RHEINHAFEN_2: 100.0,
        KNAPSACK_1: 100.0,
        KNAPSACK_2: None,
        NO_UNIT: None,
    }
    opsd_matches = pd.DataFrame(
        [
            {
                "resource_eic": resource,
                "opsd_match_level": level,
                "opsd_match_eic": (
                    resource
                    if level == "plant"
                    else _unit_eic(13)
                    if level == "block"
                    else None
                ),
                "nominal_power_mw": capacities[resource],
                "nominal_power_mw_source": (
                    "opsd_plant_2016"
                    if level == "plant"
                    else "opsd_single_block_2016"
                    if level == "block"
                    else None
                ),
                "nominal_power_mw_missing": level is None,
            }
            for resource, level in match_levels.items()
        ]
    )
    opsd_components = pd.DataFrame(
        [
            {
                "resource_eic": resource,
                "opsd_identity_row_count": 3 if resource == NEURATH else 1,
                "opsd_capacity_component_count": 3 if resource == NEURATH else 1,
                "opsd_distinct_block_eic_count": (
                    3 if resource == NEURATH else 1
                ),
                "opsd_component_capacity_sum_2016": capacities[resource],
            }
            for resource, level in match_levels.items()
            if level is not None
        ]
    )
    smard_blocks = pd.DataFrame(
        [
            {"resource_group_id": group, "block_name": f"{group}_Block"}
            for group in sorted(set(smard_groups.values()))
        ]
    )
    return {
        "baseline_resources": baseline_resources,
        "smard_resources": smard_resources,
        "resource_metadata": resource_metadata,
        "latest_metadata": latest_metadata,
        "opsd_matches": opsd_matches,
        "opsd_components": opsd_components,
        "accepted_smard_matches": accepted_smard_matches,
        "smard_blocks": smard_blocks,
    }


def _analyze(inputs: dict[str, pd.DataFrame] | None = None) -> EicStructureAnalysis:
    return analyze_eic_structure(**(_synthetic_inputs() if inputs is None else inputs))


def test_eic_structure_counts_and_grouping_layers() -> None:
    analysis = _analyze()
    summary = analysis.cohort_scope_summary.iloc[0]

    distribution = analysis.gen_units_per_resource_distribution.set_index(
        "gen_unit_count"
    )["resource_count"].to_dict()
    assert distribution == {0: 1, 1: 5, 2: 1, 7: 1}
    assert summary["baseline_resource_count"] == 8
    assert summary["resource_gen_unit_edge_count"] == 14
    assert summary["distinct_gen_unit_count"] == 14
    assert summary["gen_unit_edges_with_multiple_names"] == 0
    assert summary["exact_coordinate_group_count"] == 4
    assert summary["exact_coordinate_multi_resource_group_count"] == 3
    assert summary["resources_in_multi_coordinate_groups"] == 6
    assert summary["resources_with_missing_coordinates"] == 1
    assert summary["accepted_smard_resource_count"] == 5
    assert summary["accepted_smard_group_count"] == 4
    assert summary["accepted_smard_resources_not_in_final_cohort"] == 0
    assert summary["final_smard_resource_count"] == 5
    assert summary["final_smard_group_count"] == 4
    assert summary["final_smard_multi_resource_group_count"] == 1
    assert summary["opsd_plant_match_count"] == 5
    assert summary["opsd_block_match_count"] == 1
    assert summary["opsd_missing_match_count"] == 2
    assert "smard_catalog_block_count" in (
        analysis.smard_resource_group_summary.columns
    )
    assert "smard_block_count" not in analysis.smard_resource_group_summary.columns


@pytest.mark.parametrize("column", ["lat", "state"])
def test_parquet_and_geo_missingness_drift_is_rejected(column: str) -> None:
    inputs = _synthetic_inputs()
    is_neurath = inputs["resource_metadata"]["resource_eic"].eq(NEURATH)
    inputs["resource_metadata"].loc[is_neurath, column] = None

    with pytest.raises(ValueError, match="missingness differ"):
        _analyze(inputs)


def test_enrichment_content_hash_is_row_order_independent() -> None:
    frame = pd.DataFrame(
        {
            "resource_eic": [RHEINHAFEN_1, RHEINHAFEN_2],
            "value": [1.5, None],
        }
    )
    reordered = frame.iloc[::-1].reset_index(drop=True)
    changed = frame.copy()
    changed.loc[0, "value"] = 2.5

    assert _dataframe_content_sha256(frame) == _dataframe_content_sha256(reordered)
    assert _dataframe_content_sha256(frame) != _dataframe_content_sha256(changed)


def test_enrichment_content_hash_preserves_null_and_type_information() -> None:
    null_frame = pd.DataFrame(
        {"value": pd.Series([None], dtype="object")}
    )
    literal_frame = pd.DataFrame(
        {"value": pd.Series(["<NULL>"], dtype="object")}
    )
    integer_frame = pd.DataFrame({"value": pd.Series([1], dtype="int64")})
    float_frame = pd.DataFrame({"value": pd.Series([1.0], dtype="float64")})

    assert _dataframe_content_sha256(null_frame) != _dataframe_content_sha256(
        literal_frame
    )
    assert _dataframe_content_sha256(integer_frame) != _dataframe_content_sha256(
        float_frame
    )


def test_smard_coordinate_flag_requires_coordinates_for_every_resource() -> None:
    inputs = _synthetic_inputs()
    for frame_name in ("baseline_resources", "resource_metadata"):
        frame = inputs[frame_name]
        selected = frame["resource_eic"].eq(RHEINHAFEN_2)
        frame.loc[selected, ["lat", "lon"]] = None

    analysis = _analyze(inputs)
    rheinhafen = analysis.smard_resource_group_summary[
        analysis.smard_resource_group_summary["resource_group_id"].eq(
            "Dampfkraftwerk_Rheinhafen"
        )
    ].iloc[0]

    assert rheinhafen["resource_count"] == 2
    assert rheinhafen["exact_coordinate_group_count"] == 1
    assert rheinhafen["resources_with_recorded_coordinates"] == 1
    assert not bool(rheinhafen["all_resources_share_exact_coordinates"])


def test_missing_coordinates_are_not_grouped_together() -> None:
    inputs = _synthetic_inputs()
    additional = inputs["baseline_resources"].iloc[[-1]].copy()
    additional["resource_eic"] = "11WZ00000000000B"
    inputs["baseline_resources"] = pd.concat(
        [inputs["baseline_resources"], additional], ignore_index=True
    )
    metadata = inputs["resource_metadata"].iloc[[-1]].copy()
    metadata["resource_eic"] = "11WZ00000000000B"
    inputs["resource_metadata"] = pd.concat(
        [inputs["resource_metadata"], metadata], ignore_index=True
    )
    latest = inputs["latest_metadata"].iloc[[-1]].copy()
    latest["resource_eic"] = "11WZ00000000000B"
    latest["m_rid"] = "doc-extra"
    inputs["latest_metadata"] = pd.concat(
        [inputs["latest_metadata"], latest], ignore_index=True
    )
    opsd = inputs["opsd_matches"].iloc[[-1]].copy()
    opsd["resource_eic"] = "11WZ00000000000B"
    inputs["opsd_matches"] = pd.concat(
        [inputs["opsd_matches"], opsd], ignore_index=True
    )

    analysis = _analyze(inputs)
    missing = analysis.resource_mapping[
        analysis.resource_mapping[["lat", "lon"]].isna().any(axis=1)
    ]

    assert len(missing) == 2
    assert missing["exact_coordinate_group_id"].isna().all()
    assert missing["exact_coordinate_resource_count"].eq(0).all()
    assert len(analysis.exact_coordinate_group_summary) == 4


def test_duplicate_source_rows_and_out_of_cohort_rows_do_not_inflate_edges() -> None:
    inputs = _synthetic_inputs()
    duplicate = inputs["latest_metadata"].iloc[[0]].copy()
    outside = duplicate.copy()
    outside["m_rid"] = "outside-doc"
    outside["resource_eic"] = "11WOUT000000000A"
    outside["gen_unit_eic"] = "11WOUTUNIT00000A"
    inputs["latest_metadata"] = pd.concat(
        [inputs["latest_metadata"], duplicate, outside], ignore_index=True
    )

    analysis = _analyze(inputs)

    assert len(analysis.resource_gen_unit_edges) == 14
    assert "11WOUT000000000A" not in set(
        analysis.resource_gen_unit_edges["resource_eic"]
    )


def test_shared_gen_unit_is_reported_as_graph_edge() -> None:
    inputs = _synthetic_inputs()
    rows = inputs["latest_metadata"]
    first = rows[rows["resource_eic"].eq(KNAPSACK_1)].index[0]
    second = rows[rows["resource_eic"].eq(KNAPSACK_2)].index[0]
    rows.loc[second, "gen_unit_eic"] = rows.loc[first, "gen_unit_eic"]

    analysis = _analyze(inputs)
    shared = analysis.resource_gen_unit_edges[
        analysis.resource_gen_unit_edges["gen_unit_shared_across_resources"]
    ]

    assert analysis.cohort_scope_summary.iloc[0]["shared_gen_unit_count"] == 1
    assert len(shared) == 2
    assert shared["gen_unit_resource_count"].eq(2).all()
    assert shared["gen_unit_resource_eics"].str.contains(KNAPSACK_1, regex=False).all()
    assert shared["gen_unit_resource_eics"].str.contains(KNAPSACK_2, regex=False).all()


def test_conflicting_smard_group_mapping_is_rejected() -> None:
    inputs = _synthetic_inputs()
    conflict = inputs["smard_resources"].iloc[[1]].copy()
    conflict["resource_group_id"] = "Conflicting_Group"
    inputs["smard_resources"] = pd.concat(
        [inputs["smard_resources"], conflict], ignore_index=True
    )

    with pytest.raises(ValueError, match="multiple rows"):
        _analyze(inputs)


def test_output_smoke_writes_tables_markdown_and_figures(tmp_path: Path) -> None:
    analysis = _analyze()
    metadata = {
        "model_data_batch_id": "synthetic-batch",
        "generated_at_utc": "2026-07-15T00:00:00+00:00",
    }
    previous_layout = EdaOutputLayout.for_root(
        tmp_path,
        domain="model_inputs",
        workflow="resource_identity",
    )
    previous_layout.prepare()
    stale_report = previous_layout.reports / "obsolete_report.md"
    stale_report.write_text("obsolete", encoding="utf-8")
    previous_layout.finalize(generator="test.previous_resource_identity")

    write_analysis_outputs(analysis, output_dir=tmp_path, metadata=metadata)

    tables = tmp_path / "tables"
    intermediates = tmp_path / "intermediates"
    assert (intermediates / "resource_identity_mapping.csv").is_file()
    assert (intermediates / "resource_gen_unit_edges.csv").is_file()
    assert (tables / "shared_gen_unit_summary.csv").is_file()
    assert (tables / "accepted_smard_not_in_final_cohort.csv").is_file()
    assert (tables / "cohort_scope_summary.csv").is_file()
    assert (tmp_path / "metadata" / "analysis_metadata.json").is_file()
    assert not stale_report.exists()
    summary_path = tmp_path / "reports" / "resource_identity_summary.md"
    assert summary_path.is_file()
    summary_text = summary_path.read_text(encoding="utf-8")
    assert "descriptive co-location proxy" in summary_text
    assert "source-wide SMARD block catalogue" in summary_text
    assert "synthetic-batch" in summary_text
    assert f"{RHEINHAFEN_1} \\| {RHEINHAFEN_2}" in summary_text
    for figure_name in (
        "grouping_scope_overview",
        "group_size_distributions",
        "opsd_matching_routes",
        "selected_eic_grouping_examples",
    ):
        assert (tmp_path / "figures" / f"{figure_name}.png").is_file()
        assert (tmp_path / "figures" / f"{figure_name}.pdf").is_file()
    assert not (
        tmp_path / "figures" / "gen_units_per_resource_distribution.png"
    ).exists()

    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["domain"] == "model_inputs"
    assert manifest["workflow"] == "resource_identity"
    artifact_paths = {artifact["path"] for artifact in manifest["artifacts"]}
    assert "intermediates/resource_identity_mapping.csv" in artifact_paths
    assert "tables/cohort_scope_summary.csv" in artifact_paths
    assert "reports/resource_identity_summary.md" in artifact_paths


def test_reporting_uses_computed_summary_not_hard_coded_values(tmp_path: Path) -> None:
    analysis = _analyze()
    modified_summary = analysis.cohort_scope_summary.copy()
    modified_summary.loc[0, "baseline_resource_count"] = 99
    modified = replace(analysis, cohort_scope_summary=modified_summary)

    write_analysis_outputs(
        modified,
        output_dir=tmp_path,
        metadata={"model_data_batch_id": "modified"},
    )

    summary = (tmp_path / "reports" / "resource_identity_summary.md").read_text(
        encoding="utf-8"
    )
    assert "99 `resource_eic`" in summary


def test_database_loader_failure_preserves_previous_manifest_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    layout = EdaOutputLayout.for_root(
        tmp_path,
        domain="model_inputs",
        workflow="resource_identity",
    )
    layout.prepare()
    previous_report = layout.reports / "previous_report.md"
    previous_report.write_text("previous", encoding="utf-8")
    layout.finalize(generator="tests.previous_resource_identity")
    previous_manifest = layout.manifest_path.read_text(encoding="utf-8")

    monkeypatch.setattr(
        resource_identity,
        "validate_parquet_file_against_manifest",
        lambda *_args, **_kwargs: {"row_count": 1},
    )
    monkeypatch.setattr(
        resource_identity,
        "load_model_data_manifest",
        lambda *_args, **_kwargs: {"batch_id": "test-batch"},
    )

    def fake_parquet_snapshot(
        _path: Path,
        *,
        required_non_null_columns: tuple[str, ...] = (),
        **_kwargs: object,
    ) -> pd.DataFrame:
        if required_non_null_columns:
            return pd.DataFrame({"resource_group_id": ["group-1"]})
        return pd.DataFrame({"resource_eic": ["resource-1"]})

    monkeypatch.setattr(
        resource_identity,
        "load_parquet_resource_snapshot",
        fake_parquet_snapshot,
    )

    def fail_database_load(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("database load failed")

    monkeypatch.setattr(
        resource_identity,
        "load_database_inputs",
        fail_database_load,
    )

    with pytest.raises(RuntimeError, match="database load failed"):
        resource_identity.run_eic_resource_structure_analysis(
            baseline_parquet=tmp_path / "baseline.parquet",
            smard_parquet=tmp_path / "smard.parquet",
            manifest_path=tmp_path / "model_data_manifest.json",
            output_dir=tmp_path,
            engine=object(),
        )

    assert previous_report.read_text(encoding="utf-8") == "previous"
    assert layout.manifest_path.read_text(encoding="utf-8") == previous_manifest
