from __future__ import annotations

from pathlib import Path
import re
import xml.etree.ElementTree as ET

import pytest

from docs.scripts.generate_metadata_matching_flow import ROUTING_ANNOTATION_TEXT


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)
SVG_NAMESPACE = "http://www.w3.org/2000/svg"
XLINK_NAMESPACE = "http://www.w3.org/1999/xlink"
SVG_ASSETS = (
    Path("docs/database/postgres_er_model.svg"),
    Path("docs/matching/metadata_matching_flow.svg"),
    Path("docs/modelling/model_split_timeline.svg"),
    Path("docs/modelling/optuna_training/chronological_data_partitioning.svg"),
    Path("docs/modelling/optuna_training/two_stage_selection_and_refit.svg"),
    Path("docs/modelling/target_window_grid.svg"),
    Path("docs/modelling/timeseries_to_model_flow.svg"),
    Path("docs/modelling/timeseries_to_model_flow_portrait.svg"),
    Path("docs/source_to_timeseries_flow.svg"),
)


def _local_name(tag: str) -> str:
    return tag.rsplit("}", maxsplit=1)[-1]


def _relative_luminance(color: str, *, opacity: float = 1.0) -> float:
    channels = [
        int(color[index : index + 2], 16) / 255 for index in range(1, len(color), 2)
    ]
    blended = [opacity * channel + (1 - opacity) for channel in channels]
    linear = [
        channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in blended
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast_against_white(color: str, *, opacity: float = 1.0) -> float:
    luminance = _relative_luminance(color, opacity=opacity)
    return 1.05 / (luminance + 0.05)


@pytest.mark.parametrize("relative_path", SVG_ASSETS)
def test_svg_assets_are_self_contained_and_accessible(
    relative_path: Path,
) -> None:
    svg_path = PROJECT_ROOT / relative_path
    svg_bytes = svg_path.read_bytes()
    root = ET.fromstring(svg_bytes)
    elements = tuple(root.iter())
    ids = [
        element_id for element in elements if (element_id := element.attrib.get("id"))
    ]

    assert root.tag == f"{{{SVG_NAMESPACE}}}svg"
    assert root.attrib.get("role") == "img"
    assert len(ids) == len(set(ids))
    assert b"\r" not in svg_bytes

    view_box = tuple(float(value) for value in root.attrib["viewBox"].split())
    assert len(view_box) == 4
    assert view_box[2] > 0
    assert view_box[3] > 0

    title = root.find(f"{{{SVG_NAMESPACE}}}title")
    description = root.find(f"{{{SVG_NAMESPACE}}}desc")
    assert title is not None
    assert description is not None
    assert "".join(title.itertext()).strip()
    assert "".join(description.itertext()).strip()

    labelled_by = root.attrib.get("aria-labelledby", "").split()
    assert labelled_by == [title.attrib.get("id"), description.attrib.get("id")]
    assert all(label_id in ids for label_id in labelled_by)
    assert root.findall(f".//{{{SVG_NAMESPACE}}}text")

    referenced_ids: set[str] = set()
    for element in elements:
        assert _local_name(element.tag) not in {"foreignObject", "script"}
        assert not any(
            attribute.lower().startswith("on") for attribute in element.attrib
        )
        for attribute_value in element.attrib.values():
            referenced_ids.update(re.findall(r"url\(#([^)]+)\)", attribute_value))
        for href_name in ("href", f"{{{XLINK_NAMESPACE}}}href"):
            href = element.attrib.get(href_name)
            if href is None:
                continue
            assert href.startswith("#")
            referenced_ids.add(href[1:])

    assert referenced_ids <= set(ids)


def test_postgres_er_relation_titles_are_not_ellipsized() -> None:
    svg_path = PROJECT_ROOT / "docs" / "database" / "postgres_er_model.svg"
    root = ET.parse(svg_path).getroot()
    relation_titles = [
        "".join(element.itertext()).strip()
        for element in root.findall(f".//{{{SVG_NAMESPACE}}}text")
        if "node-title" in element.attrib.get("class", "").split()
    ]

    assert relation_titles
    assert not any(
        "..." in title or "\N{HORIZONTAL ELLIPSIS}" in title
        for title in relation_titles
    )

    assert root.find(f".//{{{SVG_NAMESPACE}}}text[@class='diagram-title']") is not None
    assert root.find(f".//{{{SVG_NAMESPACE}}}g[@class='legend']") is not None

    svg = svg_path.read_text(encoding="utf-8")
    edge_opacity = float(re.search(r"\.edge \{[^}]*opacity: ([0-9.]+)", svg).group(1))
    dependency_color = re.search(
        r"\.edge\.dependency \{ stroke: (#[0-9a-fA-F]{6})",
        svg,
    ).group(1)
    assert (
        _contrast_against_white(
            dependency_color,
            opacity=edge_opacity,
        )
        >= 3
    )


def test_metadata_matching_routing_annotations_have_text_contrast() -> None:
    assert _contrast_against_white(ROUTING_ANNOTATION_TEXT) >= 4.5
