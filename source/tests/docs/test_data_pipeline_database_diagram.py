from __future__ import annotations

from math import dist
from pathlib import Path

from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath

from docs.scripts.generate_data_flow_diagram import MATPLOTLIB_FONT
from docs.scripts.generate_data_pipeline_database_diagram import (
    DEFAULT_DETAIL_OUTPUTS,
    DETAIL_FLOW_HEIGHT,
    DETAIL_FLOW_WIDTH,
    DETAIL_PAGE_HEIGHT,
    DETAIL_PAGE_STEMS,
    DETAIL_PAGE_WIDTH,
    FlowEdge,
    ProcessNode,
    _font_points,
    _node_text_positions,
    _node_text_rows,
    _node_text_width,
    build_detailed_data_pipeline_diagrams,
    build_detailed_data_pipeline_svgs,
    write_detailed_data_pipeline_assets,
)


def _segment_crosses_node_interior(
    first: tuple[float, float],
    second: tuple[float, float],
    node: ProcessNode,
) -> bool:
    if first[0] == second[0]:
        x = first[0]
        low, high = sorted((first[1], second[1]))
        return node.left < x < node.right and max(low, node.top) < min(
            high, node.bottom
        )
    if first[1] == second[1]:
        y = first[1]
        low, high = sorted((first[0], second[0]))
        return node.top < y < node.bottom and max(low, node.left) < min(
            high, node.right
        )
    raise AssertionError(f"Diagonal edge segment: {first} -> {second}")


def _edge_crosses_node(edge: FlowEdge, node: ProcessNode) -> bool:
    return any(
        _segment_crosses_node_interior(first, second, node)
        for first, second in zip(edge.points, edge.points[1:], strict=False)
    )


def test_detailed_pipeline_svgs_expose_matching_decisions() -> None:
    svgs = build_detailed_data_pipeline_svgs()
    combined = "\n".join(svgs)

    assert len(svgs) == 2
    assert all(svg.startswith('<?xml version="1.0"') for svg in svgs)
    assert "Identity and coordinate matching" in svgs[0]
    assert "Gauge and SMARD matching before model export" in svgs[1]
    assert "Match plant EIC" in combined
    assert "Select one" in combined
    assert "Two WRatio" in combined
    assert "Check location," in combined
    assert "Rank candidates" in combined
    assert "Candidate" in combined
    assert "Keep inactive" in combined
    assert "geo.resource_" in combined
    assert "Accepted location" in combined
    assert "Current" in combined
    assert "fallback blocked" in combined
    assert "Haversine distance" in combined
    assert "Sort candidates" in combined
    assert "SMARD names" in combined
    assert "WRatio best + runner-up" in combined
    assert "Manual review" in combined
    assert "Accept /" in combined
    assert "smard.accepted_" in combined
    assert "analytics.smard_" in combined
    assert "analytics.timeseries" in combined
    assert "ml.known_at_t" in combined
    assert "ml.known_futures" in combined
    assert "Publish Parquet batch" in combined
    assert all(">Legend<" in svg for svg in svgs)
    assert "step / data state" in combined
    assert "decision" in combined
    assert "input / outcome" in combined
    assert "source / input" in combined
    assert "data / model table" in combined
    assert "published output" in combined
    assert "active path" in combined
    assert "rejected or stale" in combined
    assert "Persisted and source-derived PostgreSQL relations" not in combined
    assert DETAIL_PAGE_WIDTH / DETAIL_PAGE_HEIGHT > 1.7
    assert DETAIL_FLOW_WIDTH / DETAIL_FLOW_HEIGHT > 2.0
    for output, svg in zip(DEFAULT_DETAIL_OUTPUTS, svgs, strict=True):
        assert output.read_text(encoding="utf-8") == svg


def test_detailed_pipeline_uses_orthogonal_collision_free_paths() -> None:
    diagrams = build_detailed_data_pipeline_diagrams()
    all_nodes = [node for diagram in diagrams for node in diagram.nodes]
    all_edges = [edge for diagram in diagrams for edge in diagram.edges]
    shapes = {node.shape for node in all_nodes}

    assert len(diagrams) == 2
    assert len(all_nodes) >= 55
    assert {"round", "pill", "diamond", "hexagon"} <= shapes
    assert sum(node.shape == "diamond" for node in all_nodes) >= 7
    assert sum(node.shape == "hexagon" for node in all_nodes) >= 2
    assert all(not edge.curved for edge in all_edges)
    assert sum(len(edge.points) == 2 for edge in all_edges) >= 45
    assert sum(edge.dashed for edge in all_edges) >= 6

    for diagram in diagrams:
        for node in diagram.nodes:
            assert 0 <= node.left < node.right <= diagram.width
            assert 0 <= node.top < node.bottom <= diagram.height
        for edge in diagram.edges:
            for first, second in zip(edge.points, edge.points[1:], strict=False):
                assert first[0] == second[0] or first[1] == second[1]
            for node in diagram.nodes:
                assert not _edge_crosses_node(edge, node), (
                    f"{edge.key!r} crosses {node.key!r}"
                )


def test_detailed_pipeline_avoids_short_elbow_segments() -> None:
    violations: list[str] = []
    for diagram in build_detailed_data_pipeline_diagrams():
        for edge in diagram.edges:
            if len(edge.points) <= 2:
                continue
            for first, second in zip(edge.points, edge.points[1:], strict=False):
                segment_length = dist(first, second)
                if segment_length < 50:
                    violations.append(
                        f"{edge.key!r} contains a {segment_length:g}-unit dogleg: "
                        f"{first} -> {second}"
                    )

    assert not violations, "\n".join(violations)


def test_detailed_pipeline_text_fits_inside_every_node() -> None:
    violations: list[str] = []
    for diagram in build_detailed_data_pipeline_diagrams():
        data_units_per_point = diagram.width / (diagram.figure_width_inches * 72)

        for node in diagram.nodes:
            available_width = _node_text_width(node)
            rows = _node_text_rows(node)
            text_height = sum(size * 1.16 for _, size, _, _ in rows)
            if node.body and node.title:
                text_height += 8
            if text_height > node.height - 20:
                violations.append(
                    f"{node.key!r} text is too tall for its node: "
                    f"{text_height:.1f} > {node.height - 20:.1f}"
                )
            for line, font_size, weight, _ in rows:
                font = FontProperties(
                    family=MATPLOTLIB_FONT,
                    weight="bold" if weight == "700" else "normal",
                )
                text_path = TextPath(
                    (0, 0),
                    line,
                    prop=font,
                    size=_font_points(font_size, diagram),
                )
                rendered_width = text_path.get_extents().width * data_units_per_point
                if rendered_width > available_width:
                    violations.append(
                        f"{node.key!r} text exceeds its node: {line!r} "
                        f"({rendered_width:.1f} > {available_width:.1f})"
                    )

    assert not violations, "\n".join(violations)


def test_detailed_pipeline_text_stays_inside_decision_shapes() -> None:
    violations: list[str] = []
    for diagram in build_detailed_data_pipeline_diagrams():
        data_units_per_point = diagram.width / (diagram.figure_width_inches * 72)

        for node in diagram.nodes:
            if node.shape not in {"diamond", "hexagon"}:
                continue
            for line, baseline, font_size, weight, _ in _node_text_positions(node):
                font = FontProperties(
                    family=MATPLOTLIB_FONT,
                    weight="bold" if weight == "700" else "normal",
                )
                bounds = TextPath(
                    (0, 0),
                    line,
                    prop=font,
                    size=_font_points(font_size, diagram),
                ).get_extents()
                rendered_width = bounds.width * data_units_per_point
                text_top = baseline - bounds.ymax * data_units_per_point
                text_bottom = baseline - bounds.ymin * data_units_per_point
                farthest_y = max(
                    abs(text_top - node.center_y),
                    abs(text_bottom - node.center_y),
                )
                vertical_fraction = min(1.0, farthest_y / (node.height / 2))
                if node.shape == "diamond":
                    half_width = node.width / 2 * (1 - vertical_fraction)
                else:
                    half_width = node.width / 2 - node.width * 0.12 * vertical_fraction
                available_width = max(0.0, 2 * (half_width - 6))
                if rendered_width > available_width:
                    violations.append(
                        f"{node.key!r} line crosses its {node.shape}: {line!r} "
                        f"({rendered_width:.1f} > {available_width:.1f})"
                    )

    assert not violations, "\n".join(violations)


def test_detailed_pipeline_writer_synchronizes_thesis_assets(
    tmp_path: Path,
) -> None:
    output_dir = tmp_path / "docs"
    thesis_images = tmp_path / "Thesis" / "images"

    written = write_detailed_data_pipeline_assets(
        output_dir,
        thesis_images_dir=thesis_images,
    )

    expected: list[Path] = []
    for stem in DETAIL_PAGE_STEMS:
        expected.append(output_dir / f"{stem}.svg")
        expected.extend(
            thesis_images / f"{stem}{suffix}" for suffix in (".svg", ".pdf", ".png")
        )
    assert written == expected

    for stem in DETAIL_PAGE_STEMS:
        docs_svg = output_dir / f"{stem}.svg"
        thesis_stem = thesis_images / stem
        assert thesis_stem.with_suffix(".svg").read_text(
            encoding="utf-8"
        ) == docs_svg.read_text(encoding="utf-8")
        assert thesis_stem.with_suffix(".pdf").read_bytes().startswith(b"%PDF")
        assert thesis_stem.with_suffix(".png").read_bytes().startswith(b"\x89PNG")
