"""Export a PostgreSQL database schema as an ER model."""

from __future__ import annotations

import argparse
from html import escape
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Connection

from environment.configloader import get_postgres_engine

DEFAULT_SECTION = "local PostgreSQL powerplant_unavailability"
DEFAULT_OUT_MD = "docs/database/postgres_er_model.md"
DEFAULT_OUT_SVG = "docs/database/postgres_er_model.svg"
RELATION_KIND_LABELS = {
    "r": "TABLE",
    "p": "PARTITIONED TABLE",
    "v": "VIEW",
    "m": "MATERIALIZED VIEW",
    "f": "FOREIGN TABLE",
}
SVG_MARGIN = 32
SVG_SCHEMA_HEADER_HEIGHT = 32
SVG_COLUMN_WIDTH = 310
SVG_COLUMN_GAP = 36
SVG_NODE_WIDTH = 290
SVG_NODE_GAP = 18
SVG_NODE_MIN_HEIGHT = 74
SVG_NODE_HEADER_HEIGHT = 42
SVG_NODE_TITLE_LINE_HEIGHT = 15
SVG_ROW_HEIGHT = 18
SVG_TEXT_MAX_LENGTH = 44
SVG_EDGE_LANE_COUNT = 8
SVG_EDGE_LANE_SPACING = 10
SVG_EDGE_SIDE_OFFSET = 14
SVG_EDGE_SIDE_SPACING = 7
SVG_TOP_EDGE_GUTTER_HEIGHT = 164
SVG_TOP_EDGE_BUS_Y = 108
SVG_BOTTOM_EDGE_GUTTER_HEIGHT = 120
SVG_ADJACENT_COLUMN_GAP_MAX = (
    SVG_COLUMN_GAP + (SVG_COLUMN_WIDTH - SVG_NODE_WIDTH) + SVG_EDGE_SIDE_OFFSET
)


@dataclass(frozen=True)
class DbColumn:
    """Column metadata for an exported PostgreSQL relation."""

    name: str
    data_type: str
    ordinal_position: int
    is_nullable: bool
    comment: str | None = None


@dataclass
class DbRelation:
    """Table-like PostgreSQL object included in the ER export."""

    oid: int
    schema: str
    name: str
    relation_kind: str
    comment: str | None = None
    columns: list[DbColumn] = field(default_factory=list)
    primary_key_columns: list[str] = field(default_factory=list)
    foreign_key_columns: set[str] = field(default_factory=set)

    @property
    def qualified_name(self) -> str:
        """Return the human-readable schema-qualified relation name."""

        return f"{self.schema}.{self.name}"

    @property
    def object_type(self) -> str:
        """Return a stable object-type label for documentation output."""

        return RELATION_KIND_LABELS.get(self.relation_kind, self.relation_kind)


@dataclass(frozen=True)
class ForeignKey:
    """Foreign-key relationship between two exported relations."""

    constraint_name: str
    source_oid: int
    target_oid: int
    source_columns: tuple[str, ...]
    target_columns: tuple[str, ...]
    nullable: bool


@dataclass(frozen=True)
class ViewDependency:
    """Dependency edge from a view/materialized view to another relation."""

    dependent_oid: int
    source_oid: int


@dataclass(frozen=True)
class ErModel:
    """Collected metadata for an ER model export."""

    relations: list[DbRelation]
    foreign_keys: list[ForeignKey]
    view_dependencies: list[ViewDependency]


@dataclass(frozen=True)
class SvgBox:
    """Absolute box coordinates for a relation in the SVG diagram."""

    x: int
    y: int
    width: int
    height: int

    @property
    def center_x(self) -> float:
        """Return the horizontal center coordinate."""

        return self.x + self.width / 2

    @property
    def center_y(self) -> float:
        """Return the vertical center coordinate."""

        return self.y + self.height / 2


def _schema_filter_clause(schema_names: list[str] | None, sql_alias: str = "n") -> str:
    if schema_names:
        return f"{sql_alias}.nspname = ANY(:schema_names)"
    return f"{sql_alias}.nspname NOT IN ('pg_catalog', 'information_schema')"


def fetch_relations(
    conn: Connection,
    schema_names: list[str] | None,
    *,
    include_views: bool,
) -> list[DbRelation]:
    """Fetch PostgreSQL table, view and materialized-view metadata.

    Args:
        conn: Open SQLAlchemy database connection.
        schema_names: Optional list of schema names to export.
        include_views: Whether to include normal and materialized views.

    Returns:
        Relation objects without column or constraint metadata.
    """

    relkinds = ("r", "p", "f", "v", "m") if include_views else ("r", "p", "f")
    query = text(
        f"""
        SELECT
            c.oid::bigint AS relation_oid,
            n.nspname AS schema_name,
            c.relname AS relation_name,
            c.relkind::text AS relation_kind,
            obj_description(c.oid, 'pg_class') AS relation_comment
        FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n
          ON n.oid = c.relnamespace
        WHERE c.relkind::text = ANY(:relkinds)
          AND {_schema_filter_clause(schema_names)}
        ORDER BY n.nspname, c.relkind, c.relname;
        """
    )

    rows = conn.execute(
        query,
        {
            "relkinds": list(relkinds),
            "schema_names": schema_names or [],
        },
    ).mappings()

    return [
        DbRelation(
            oid=int(row["relation_oid"]),
            schema=str(row["schema_name"]),
            name=str(row["relation_name"]),
            relation_kind=str(row["relation_kind"]),
            comment=str(row["relation_comment"]) if row["relation_comment"] else None,
        )
        for row in rows
    ]


def fetch_columns(
    conn: Connection, relation_oids: list[int]
) -> dict[int, list[DbColumn]]:
    """Fetch columns for the selected relations."""

    if not relation_oids:
        return {}

    query = text(
        """
        SELECT
            c.oid::bigint AS relation_oid,
            a.attname AS column_name,
            pg_catalog.format_type(a.atttypid, a.atttypmod) AS data_type,
            a.attnum::int AS ordinal_position,
            NOT a.attnotnull AS is_nullable,
            col_description(c.oid, a.attnum) AS column_comment
        FROM pg_catalog.pg_attribute a
        JOIN pg_catalog.pg_class c
          ON c.oid = a.attrelid
        WHERE c.oid = ANY(:relation_oids)
          AND a.attnum > 0
          AND NOT a.attisdropped
        ORDER BY c.oid, a.attnum;
        """
    )

    columns_by_relation: dict[int, list[DbColumn]] = {}
    rows = conn.execute(query, {"relation_oids": relation_oids}).mappings()
    for row in rows:
        relation_oid = int(row["relation_oid"])
        columns_by_relation.setdefault(relation_oid, []).append(
            DbColumn(
                name=str(row["column_name"]),
                data_type=str(row["data_type"]),
                ordinal_position=int(row["ordinal_position"]),
                is_nullable=bool(row["is_nullable"]),
                comment=str(row["column_comment"]) if row["column_comment"] else None,
            )
        )

    return columns_by_relation


def fetch_primary_keys(
    conn: Connection, relation_oids: list[int]
) -> dict[int, list[str]]:
    """Fetch primary-key columns for the selected relations."""

    if not relation_oids:
        return {}

    query = text(
        """
        SELECT
            con.conrelid::bigint AS relation_oid,
            att.attname AS column_name,
            key_cols.ordinality AS key_position
        FROM pg_catalog.pg_constraint con
        JOIN LATERAL unnest(con.conkey) WITH ORDINALITY AS key_cols(attnum, ordinality)
          ON true
        JOIN pg_catalog.pg_attribute att
          ON att.attrelid = con.conrelid
         AND att.attnum = key_cols.attnum
        WHERE con.contype = 'p'
          AND con.conrelid = ANY(:relation_oids)
        ORDER BY con.conrelid, key_cols.ordinality;
        """
    )

    primary_keys: dict[int, list[str]] = {}
    rows = conn.execute(query, {"relation_oids": relation_oids}).mappings()
    for row in rows:
        primary_keys.setdefault(int(row["relation_oid"]), []).append(
            str(row["column_name"])
        )

    return primary_keys


def fetch_foreign_keys(conn: Connection, relation_oids: list[int]) -> list[ForeignKey]:
    """Fetch foreign-key relationships where both relation ends are selected."""

    if not relation_oids:
        return []

    query = text(
        """
        SELECT
            con.oid::bigint AS constraint_oid,
            con.conname AS constraint_name,
            con.conrelid::bigint AS source_oid,
            con.confrelid::bigint AS target_oid,
            array_agg(src_att.attname ORDER BY key_cols.ordinality) AS source_columns,
            array_agg(dst_att.attname ORDER BY key_cols.ordinality) AS target_columns,
            bool_or(NOT src_att.attnotnull) AS nullable
        FROM pg_catalog.pg_constraint con
        JOIN LATERAL unnest(con.conkey, con.confkey)
             WITH ORDINALITY AS key_cols(src_attnum, dst_attnum, ordinality)
          ON true
        JOIN pg_catalog.pg_attribute src_att
          ON src_att.attrelid = con.conrelid
         AND src_att.attnum = key_cols.src_attnum
        JOIN pg_catalog.pg_attribute dst_att
          ON dst_att.attrelid = con.confrelid
         AND dst_att.attnum = key_cols.dst_attnum
        WHERE con.contype = 'f'
          AND con.conrelid = ANY(:relation_oids)
          AND con.confrelid = ANY(:relation_oids)
        GROUP BY con.oid, con.conname, con.conrelid, con.confrelid
        ORDER BY con.conrelid, con.confrelid, con.conname;
        """
    )

    rows = conn.execute(query, {"relation_oids": relation_oids}).mappings()
    return [
        ForeignKey(
            constraint_name=str(row["constraint_name"]),
            source_oid=int(row["source_oid"]),
            target_oid=int(row["target_oid"]),
            source_columns=tuple(row["source_columns"]),
            target_columns=tuple(row["target_columns"]),
            nullable=bool(row["nullable"]),
        )
        for row in rows
    ]


def fetch_view_dependencies(
    conn: Connection, relation_oids: list[int]
) -> list[ViewDependency]:
    """Fetch dependency edges from exported views to exported source relations."""

    if not relation_oids:
        return []

    query = text(
        """
        SELECT DISTINCT
            dependent.oid::bigint AS dependent_oid,
            source.oid::bigint AS source_oid
        FROM pg_catalog.pg_rewrite rewrite
        JOIN pg_catalog.pg_class dependent
          ON dependent.oid = rewrite.ev_class
        JOIN pg_catalog.pg_depend dep
          ON dep.classid = 'pg_rewrite'::regclass
         AND dep.objid = rewrite.oid
        JOIN pg_catalog.pg_class source
          ON source.oid = dep.refobjid
        WHERE dependent.oid = ANY(:relation_oids)
          AND source.oid = ANY(:relation_oids)
          AND dependent.oid <> source.oid
          AND dependent.relkind IN ('v', 'm')
          AND source.relkind IN ('r', 'p', 'f', 'v', 'm')
        ORDER BY dependent_oid, source_oid;
        """
    )

    rows = conn.execute(query, {"relation_oids": relation_oids}).mappings()
    return [
        ViewDependency(
            dependent_oid=int(row["dependent_oid"]),
            source_oid=int(row["source_oid"]),
        )
        for row in rows
    ]


def fetch_er_model(
    section: str,
    schema_names: list[str] | None,
    *,
    include_views: bool,
    include_view_dependencies: bool,
) -> ErModel:
    """Fetch all metadata required for the ER model export."""

    engine = get_postgres_engine(section=section)
    with engine.connect() as conn:
        relations = fetch_relations(conn, schema_names, include_views=include_views)
        relation_oids = [relation.oid for relation in relations]
        columns_by_relation = fetch_columns(conn, relation_oids)
        primary_keys = fetch_primary_keys(conn, relation_oids)
        foreign_keys = fetch_foreign_keys(conn, relation_oids)
        view_dependencies = (
            fetch_view_dependencies(conn, relation_oids)
            if include_view_dependencies
            else []
        )

    foreign_key_columns_by_relation: dict[int, set[str]] = {}
    for foreign_key in foreign_keys:
        foreign_key_columns_by_relation.setdefault(
            foreign_key.source_oid, set()
        ).update(foreign_key.source_columns)

    for relation in relations:
        relation.columns = columns_by_relation.get(relation.oid, [])
        relation.primary_key_columns = primary_keys.get(relation.oid, [])
        relation.foreign_key_columns = foreign_key_columns_by_relation.get(
            relation.oid, set()
        )

    return ErModel(
        relations=relations,
        foreign_keys=foreign_keys,
        view_dependencies=view_dependencies,
    )


def sanitize_mermaid_identifier(value: str) -> str:
    """Return an identifier that is safe for Mermaid ER syntax."""

    sanitized = re.sub(r"[^A-Za-z0-9_]+", "_", value).strip("_")
    if not sanitized:
        return "unnamed"
    if sanitized[0].isdigit():
        return f"n_{sanitized}"
    return sanitized


def build_entity_names(relations: list[DbRelation]) -> dict[int, str]:
    """Build deterministic Mermaid entity names for exported relations."""

    used_names: set[str] = set()
    names: dict[int, str] = {}

    for relation in relations:
        base_name = sanitize_mermaid_identifier(f"{relation.schema}__{relation.name}")
        candidate = base_name
        suffix = 2
        while candidate in used_names:
            candidate = f"{base_name}_{suffix}"
            suffix += 1

        used_names.add(candidate)
        names[relation.oid] = candidate

    return names


def _escape_mermaid_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', r"\"")


def _compact_data_type(data_type: str) -> str:
    return sanitize_mermaid_identifier(data_type.lower())


def _column_key_label(relation: DbRelation, column: DbColumn) -> str:
    labels: list[str] = []
    if column.name in relation.primary_key_columns:
        labels.append("PK")
    if column.name in relation.foreign_key_columns:
        labels.append("FK")
    return ",".join(labels)


def _selected_columns(relation: DbRelation, column_mode: str) -> list[DbColumn]:
    if column_mode == "none":
        return []
    if column_mode == "keys":
        key_columns = set(relation.primary_key_columns) | relation.foreign_key_columns
        return [column for column in relation.columns if column.name in key_columns]
    return relation.columns


def _render_column_line(relation: DbRelation, column: DbColumn) -> str:
    data_type = _compact_data_type(column.data_type)
    column_name = sanitize_mermaid_identifier(column.name)
    key_label = _column_key_label(relation, column)
    comment_parts: list[str] = []
    if column_name != column.name:
        comment_parts.append(f"source: {column.name}")
    if column.comment:
        comment_parts.append(column.comment)

    line = f"        {data_type} {column_name}"
    if key_label:
        line += f" {key_label}"
    if comment_parts:
        line += f' "{_escape_mermaid_label("; ".join(comment_parts))}"'
    return line


def render_mermaid_er(model: ErModel, *, column_mode: str) -> str:
    """Render the ER model as Mermaid ``erDiagram`` syntax."""

    entity_names = build_entity_names(model.relations)
    lines = ["erDiagram"]

    for foreign_key in model.foreign_keys:
        source_name = entity_names[foreign_key.source_oid]
        target_name = entity_names[foreign_key.target_oid]
        target_cardinality = "|o" if foreign_key.nullable else "||"
        source_columns = ", ".join(foreign_key.source_columns)
        target_columns = ", ".join(foreign_key.target_columns)
        label = f"{foreign_key.constraint_name}: {source_columns} -> {target_columns}"
        lines.append(
            f"    {target_name} {target_cardinality}--o{{ {source_name} : "
            f'"{_escape_mermaid_label(label)}"'
        )

    foreign_key_pairs = {
        (foreign_key.source_oid, foreign_key.target_oid)
        for foreign_key in model.foreign_keys
    }
    for dependency in model.view_dependencies:
        if (dependency.dependent_oid, dependency.source_oid) in foreign_key_pairs:
            continue
        dependent_name = entity_names[dependency.dependent_oid]
        source_name = entity_names[dependency.source_oid]
        lines.append(f'    {source_name} ||--o{{ {dependent_name} : "uses"')

    for relation in model.relations:
        entity_name = entity_names[relation.oid]
        selected_columns = _selected_columns(relation, column_mode)
        lines.append(f"    {entity_name} {{")
        if selected_columns:
            for column in selected_columns:
                lines.append(_render_column_line(relation, column))
        else:
            object_type = sanitize_mermaid_identifier(relation.object_type.lower())
            lines.append(
                f'        {object_type} relation_type "{relation.qualified_name}"'
            )
        lines.append("    }")

    return "\n".join(lines)


def _truncate_svg_text(value: str, max_length: int = SVG_TEXT_MAX_LENGTH) -> str:
    if len(value) <= max_length:
        return value
    return value[: max_length - 3] + "..."


def _wrap_svg_text(
    value: str, max_length: int = SVG_TEXT_MAX_LENGTH
) -> tuple[str, ...]:
    """Wrap an identifier at stable PostgreSQL name separators."""

    if max_length < 1:
        raise ValueError("max_length must be positive")

    lines: list[str] = []
    remaining = value
    while len(remaining) > max_length:
        separator_index = max(
            remaining.rfind(".", 1, max_length),
            remaining.rfind("_", 1, max_length),
        )
        split_index = (
            separator_index + 1 if separator_index >= max_length // 2 else max_length
        )
        lines.append(remaining[:split_index])
        remaining = remaining[split_index:]
    lines.append(remaining)
    return tuple(lines)


def _svg_column_labels(relation: DbRelation, column_mode: str) -> list[tuple[str, str]]:
    selected_columns = _selected_columns(relation, column_mode)
    if not selected_columns:
        return [(relation.object_type, relation.qualified_name)]

    labels: list[tuple[str, str]] = []
    for column in selected_columns:
        key_label = _column_key_label(relation, column)
        prefix = f"{key_label} " if key_label else ""
        label = f"{prefix}{column.name}: {column.data_type}"
        labels.append((label, label))

    return labels


def _svg_node_height(relation: DbRelation, column_mode: str) -> int:
    row_count = max(1, len(_svg_column_labels(relation, column_mode)))
    title_line_count = len(_wrap_svg_text(relation.qualified_name))
    header_height = (
        SVG_NODE_HEADER_HEIGHT + (title_line_count - 1) * SVG_NODE_TITLE_LINE_HEIGHT
    )
    return max(
        SVG_NODE_MIN_HEIGHT,
        header_height + SVG_ROW_HEIGHT * row_count + 14,
    )


def _group_relations_by_schema(
    relations: list[DbRelation],
) -> tuple[list[str], dict[str, list[DbRelation]]]:
    schema_names: list[str] = []
    grouped: dict[str, list[DbRelation]] = {}

    for relation in relations:
        if relation.schema not in grouped:
            schema_names.append(relation.schema)
            grouped[relation.schema] = []
        grouped[relation.schema].append(relation)

    return schema_names, grouped


def _layout_svg_boxes(
    relations: list[DbRelation],
    *,
    column_mode: str,
) -> tuple[dict[int, SvgBox], dict[str, int], int, int, int, int]:
    schema_names, grouped = _group_relations_by_schema(relations)
    boxes: dict[int, SvgBox] = {}
    schema_x: dict[str, int] = {}
    content_top = SVG_MARGIN + SVG_TOP_EDGE_GUTTER_HEIGHT
    max_y = content_top + SVG_SCHEMA_HEADER_HEIGHT

    for schema_index, schema_name in enumerate(schema_names):
        x = SVG_MARGIN + schema_index * (SVG_COLUMN_WIDTH + SVG_COLUMN_GAP)
        schema_x[schema_name] = x
        y = content_top + SVG_SCHEMA_HEADER_HEIGHT

        for relation in grouped[schema_name]:
            height = _svg_node_height(relation, column_mode)
            boxes[relation.oid] = SvgBox(x=x, y=y, width=SVG_NODE_WIDTH, height=height)
            y += height + SVG_NODE_GAP

        max_y = max(max_y, y)

    schema_count = max(1, len(schema_names))
    width = (
        SVG_MARGIN * 2
        + schema_count * SVG_COLUMN_WIDTH
        + max(0, schema_count - 1) * SVG_COLUMN_GAP
    )
    content_bottom = max_y - SVG_NODE_GAP
    height = max(180, content_bottom + SVG_MARGIN + SVG_BOTTOM_EDGE_GUTTER_HEIGHT)
    return boxes, schema_x, width, height, content_top, content_bottom


def _svg_side_port(box: SvgBox, side: str) -> tuple[float, float]:
    x = box.x + box.width if side == "right" else box.x
    return x, box.center_y


def _svg_side_lane_x(
    box: SvgBox, side: str, edge_index: int, diagram_width: int
) -> float:
    offset = (
        SVG_EDGE_SIDE_OFFSET
        + (edge_index % SVG_EDGE_LANE_COUNT) * SVG_EDGE_SIDE_SPACING
    )
    if side == "right":
        return min(box.x + box.width + offset, diagram_width - SVG_MARGIN / 2)
    return max(box.x - offset, SVG_MARGIN / 2)


def _svg_adjacent_gap_lane_x(
    source_box: SvgBox,
    target_box: SvgBox,
    edge_index: int,
) -> float | None:
    if target_box.center_x > source_box.center_x:
        gap_start = source_box.x + source_box.width
        gap_end = target_box.x
    else:
        gap_start = target_box.x + target_box.width
        gap_end = source_box.x

    gap_width = gap_end - gap_start
    if gap_width <= SVG_EDGE_SIDE_OFFSET or gap_width > SVG_ADJACENT_COLUMN_GAP_MAX:
        return None

    offset = (
        SVG_EDGE_SIDE_OFFSET
        + (edge_index % SVG_EDGE_LANE_COUNT) * SVG_EDGE_SIDE_SPACING
    )
    return min(gap_end - SVG_EDGE_SIDE_SPACING, gap_start + offset)


def _svg_edge_bus_y(
    source_box: SvgBox,
    target_box: SvgBox,
    *,
    edge_index: int,
    content_top: int,
    content_bottom: int,
) -> float:
    lane = edge_index % SVG_EDGE_LANE_COUNT
    content_mid_y = (content_top + content_bottom) / 2
    edge_mid_y = (source_box.center_y + target_box.center_y) / 2
    if edge_mid_y < content_mid_y:
        return SVG_TOP_EDGE_BUS_Y + lane * SVG_EDGE_LANE_SPACING
    return content_bottom + 18 + lane * SVG_EDGE_LANE_SPACING


def _svg_edge_path(
    source_box: SvgBox,
    target_box: SvgBox,
    *,
    edge_index: int,
    diagram_width: int,
    content_top: int,
    content_bottom: int,
) -> str:
    if abs(source_box.center_x - target_box.center_x) < 1:
        side = "right"
        sx, sy = _svg_side_port(source_box, side)
        tx, ty = _svg_side_port(target_box, side)
        lane_x = _svg_side_lane_x(source_box, side, edge_index, diagram_width)
        return (
            f"M {sx:.1f} {sy:.1f} "
            f"L {lane_x:.1f} {sy:.1f} "
            f"L {lane_x:.1f} {ty:.1f} "
            f"L {tx:.1f} {ty:.1f}"
        )

    if target_box.center_x > source_box.center_x:
        source_side = "right"
        target_side = "left"
    else:
        source_side = "left"
        target_side = "right"

    sx, sy = _svg_side_port(source_box, source_side)
    tx, ty = _svg_side_port(target_box, target_side)
    adjacent_gap_lane_x = _svg_adjacent_gap_lane_x(source_box, target_box, edge_index)
    if adjacent_gap_lane_x is not None:
        return (
            f"M {sx:.1f} {sy:.1f} "
            f"L {adjacent_gap_lane_x:.1f} {sy:.1f} "
            f"L {adjacent_gap_lane_x:.1f} {ty:.1f} "
            f"L {tx:.1f} {ty:.1f}"
        )

    source_lane_x = _svg_side_lane_x(source_box, source_side, edge_index, diagram_width)
    target_lane_x = _svg_side_lane_x(target_box, target_side, edge_index, diagram_width)
    bus_y = _svg_edge_bus_y(
        source_box,
        target_box,
        edge_index=edge_index,
        content_top=content_top,
        content_bottom=content_bottom,
    )
    return (
        f"M {sx:.1f} {sy:.1f} "
        f"L {source_lane_x:.1f} {sy:.1f} "
        f"L {source_lane_x:.1f} {bus_y:.1f} "
        f"L {target_lane_x:.1f} {bus_y:.1f} "
        f"L {target_lane_x:.1f} {ty:.1f} "
        f"L {tx:.1f} {ty:.1f}"
    )


def _svg_relation_class(relation: DbRelation) -> str:
    return sanitize_mermaid_identifier(relation.object_type.lower())


def _render_svg_edge(
    boxes: dict[int, SvgBox],
    source_oid: int,
    target_oid: int,
    *,
    label: str,
    edge_class: str,
    edge_index: int,
    diagram_width: int,
    content_top: int,
    content_bottom: int,
) -> str:
    source_box = boxes[source_oid]
    target_box = boxes[target_oid]
    path = _svg_edge_path(
        source_box,
        target_box,
        edge_index=edge_index,
        diagram_width=diagram_width,
        content_top=content_top,
        content_bottom=content_bottom,
    )
    marker_id = "arrow-fk" if edge_class == "fk" else "arrow-dependency"
    return (
        f'    <path class="edge {edge_class}" d="{path}" marker-end="url(#{marker_id})">'
        f"<title>{escape(label)}</title></path>"
    )


def _render_svg_node(
    relation: DbRelation, box: SvgBox, *, column_mode: str
) -> list[str]:
    relation_class = _svg_relation_class(relation)
    labels = _svg_column_labels(relation, column_mode)
    title_lines = _wrap_svg_text(relation.qualified_name)
    title_x = box.x + 12
    header_height = (
        SVG_NODE_HEADER_HEIGHT + (len(title_lines) - 1) * SVG_NODE_TITLE_LINE_HEIGHT
    )
    lines = [
        (
            f'    <g class="node {relation_class}" '
            f'aria-label="{escape(relation.qualified_name)}; {escape(relation.object_type)}">'
        ),
        f"      <title>{escape(relation.qualified_name)} ({escape(relation.object_type)})</title>",
        (
            f'      <rect x="{box.x}" y="{box.y}" width="{box.width}" '
            f'height="{box.height}" rx="6" ry="6" />'
        ),
        f'      <text class="node-title" x="{title_x}" y="{box.y + 20}">',
    ]
    for line_index, title_line in enumerate(title_lines):
        lines.append(
            (
                f'        <tspan x="{title_x}" '
                f'y="{box.y + 20 + line_index * SVG_NODE_TITLE_LINE_HEIGHT}">'
                f"{escape(title_line)}</tspan>"
            )
        )
    lines.extend(
        [
            "      </text>",
            (
                f'      <text class="node-type" x="{title_x}" '
                f'y="{box.y + 36 + (len(title_lines) - 1) * SVG_NODE_TITLE_LINE_HEIGHT}">'
                f"{escape(relation.object_type)}</text>"
            ),
            (
                f'      <line class="node-divider" x1="{box.x}" '
                f'y1="{box.y + header_height}" x2="{box.x + box.width}" '
                f'y2="{box.y + header_height}" />'
            ),
        ]
    )

    text_y = box.y + header_height + 18
    for label, full_label in labels:
        lines.append(
            f'      <text class="node-column" x="{box.x + 12}" y="{text_y}">'
            f"<title>{escape(full_label)}</title>"
            f"{escape(_truncate_svg_text(label))}</text>"
        )
        text_y += SVG_ROW_HEIGHT

    lines.append("    </g>")
    return lines


def render_svg_er(model: ErModel, *, column_mode: str) -> str:
    """Render the ER model as a standalone SVG diagram."""

    boxes, schema_x, width, height, content_top, content_bottom = _layout_svg_boxes(
        model.relations,
        column_mode=column_mode,
    )
    schema_names, grouped = _group_relations_by_schema(model.relations)
    relation_by_oid = {relation.oid: relation for relation in model.relations}

    edge_description = "dashed dark-gray arrows are view dependencies."
    foreign_key_legend_lines: list[str] = []
    dependency_legend_x = 405
    if model.foreign_keys:
        edge_description = (
            "solid blue arrows are foreign keys and dashed dark-gray arrows are "
            "view dependencies."
        )
        foreign_key_legend_lines = [
            (
                '    <line class="legend-line fk" x1="405" y1="75" x2="443" '
                'y2="75" marker-end="url(#arrow-fk)" />'
            ),
            '    <text x="456" y="79">Foreign key</text>',
        ]
        dependency_legend_x = 565

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">'
        ),
        '  <title id="title">PostgreSQL ER Model</title>',
        (
            '  <desc id="desc">Database relations grouped by schema. Table-like '
            "relations, views and materialized views use distinct fills; "
            f"{edge_description}</desc>"
        ),
        "  <defs>",
        (
            '    <marker id="arrow-dependency" markerWidth="8" markerHeight="8" '
            'refX="7" refY="4" orient="auto" markerUnits="strokeWidth">'
        ),
        '      <path d="M 0 0 L 8 4 L 0 8 z" fill="#4b5563" />',
        "    </marker>",
        (
            '    <marker id="arrow-fk" markerWidth="8" markerHeight="8" '
            'refX="7" refY="4" orient="auto" markerUnits="strokeWidth">'
        ),
        '      <path d="M 0 0 L 8 4 L 0 8 z" fill="#1f6feb" />',
        "    </marker>",
        "  </defs>",
        "  <style>",
        '    svg { font-family: "DejaVu Sans", sans-serif; }',
        "    .diagram-title { fill: #1f2328; font-size: 20px; font-weight: 700; }",
        "    .diagram-subtitle { fill: #57606a; font-size: 11px; }",
        "    .legend text { fill: #24292f; font-size: 10.5px; }",
        "    .legend-swatch { stroke-width: 1.2; }",
        "    .legend-swatch.table { fill: #f6f8fa; stroke: #57606a; }",
        "    .legend-swatch.view { fill: #fff8f0; stroke: #bc6c25; }",
        "    .legend-swatch.materialized-view { fill: #f1f8ff; stroke: #0969da; }",
        "    .legend-line { fill: none; stroke-linecap: round; }",
        "    .legend-line.fk { stroke: #1f6feb; stroke-width: 1.7; }",
        "    .legend-line.dependency { stroke: #4b5563; stroke-width: 1.4; stroke-dasharray: 4 4; }",
        "    .schema-title { fill: #22272e; font-size: 14px; font-weight: 700; }",
        "    .schema-count { fill: #6e7781; font-size: 11px; }",
        "    .edge { fill: none; opacity: 0.9; stroke-linecap: round; stroke-linejoin: round; }",
        "    .edge.dependency { stroke: #4b5563; stroke-width: 1.4; stroke-dasharray: 4 4; }",
        "    .edge.fk { stroke: #1f6feb; stroke-width: 1.7; }",
        "    .node rect { stroke-width: 1.2; }",
        "    .node.table rect, .node.partitioned_table rect, .node.foreign_table rect { fill: #f6f8fa; stroke: #57606a; }",
        "    .node.view rect { fill: #fff8f0; stroke: #bc6c25; }",
        "    .node.materialized_view rect { fill: #f1f8ff; stroke: #0969da; }",
        "    .node-title { fill: #24292f; font-size: 12px; font-weight: 700; }",
        "    .node-type { fill: #6e7781; font-size: 10px; text-transform: uppercase; }",
        "    .node-column { fill: #24292f; font-size: 10.5px; }",
        "    .node-divider { stroke: rgba(27,31,36,0.14); stroke-width: 1; }",
        "  </style>",
        f'  <rect width="{width}" height="{height}" fill="#ffffff" />',
        f'  <text class="diagram-title" x="{SVG_MARGIN}" y="32">PostgreSQL ER model</text>',
        (
            f'  <text class="diagram-subtitle" x="{SVG_MARGIN}" y="51">'
            f"{len(model.relations)} relations across {len(schema_names)} schemas; "
            f"{len(model.view_dependencies)} view dependencies</text>"
        ),
        '  <g class="legend" aria-label="Diagram legend">',
        f'    <rect class="legend-swatch table" x="{SVG_MARGIN}" y="69" width="18" height="12" rx="2" />',
        f'    <text x="{SVG_MARGIN + 26}" y="79">Table</text>',
        '    <rect class="legend-swatch view" x="130" y="69" width="18" height="12" rx="2" />',
        '    <text x="156" y="79">View</text>',
        '    <rect class="legend-swatch materialized-view" x="216" y="69" width="18" height="12" rx="2" />',
        '    <text x="242" y="79">Materialized view</text>',
        *foreign_key_legend_lines,
        (
            f'    <line class="legend-line dependency" x1="{dependency_legend_x}" '
            f'y1="75" x2="{dependency_legend_x + 38}" y2="75" '
            'marker-end="url(#arrow-dependency)" />'
        ),
        f'    <text x="{dependency_legend_x + 51}" y="79">View dependency</text>',
        "  </g>",
    ]

    edge_lines: list[str] = []
    edge_index = 0
    for foreign_key in model.foreign_keys:
        source = relation_by_oid[foreign_key.source_oid]
        target = relation_by_oid[foreign_key.target_oid]
        label = (
            f"FK {foreign_key.constraint_name}: {source.qualified_name} "
            f"({', '.join(foreign_key.source_columns)}) -> "
            f"{target.qualified_name} ({', '.join(foreign_key.target_columns)})"
        )
        edge_lines.append(
            _render_svg_edge(
                boxes,
                foreign_key.target_oid,
                foreign_key.source_oid,
                label=label,
                edge_class="fk",
                edge_index=edge_index,
                diagram_width=width,
                content_top=content_top,
                content_bottom=content_bottom,
            )
        )
        edge_index += 1

    foreign_key_pairs = {
        (foreign_key.source_oid, foreign_key.target_oid)
        for foreign_key in model.foreign_keys
    }
    for dependency in model.view_dependencies:
        if (dependency.dependent_oid, dependency.source_oid) in foreign_key_pairs:
            continue
        dependent = relation_by_oid[dependency.dependent_oid]
        source = relation_by_oid[dependency.source_oid]
        label = f"uses: {source.qualified_name} -> {dependent.qualified_name}"
        edge_lines.append(
            _render_svg_edge(
                boxes,
                dependency.source_oid,
                dependency.dependent_oid,
                label=label,
                edge_class="dependency",
                edge_index=edge_index,
                diagram_width=width,
                content_top=content_top,
                content_bottom=content_bottom,
            )
        )
        edge_index += 1

    for schema_name in schema_names:
        x = schema_x[schema_name]
        relation_count = len(grouped[schema_name])
        lines.extend(
            [
                (
                    f'    <text class="schema-title" x="{x}" y="{content_top + 3}">'
                    f"{escape(schema_name)}</text>"
                ),
                (
                    f'    <text class="schema-count" x="{x}" y="{content_top + 19}">'
                    f"{relation_count} relations</text>"
                ),
            ]
        )

    for relation in model.relations:
        lines.extend(
            _render_svg_node(relation, boxes[relation.oid], column_mode=column_mode)
        )

    lines.extend(edge_lines)
    lines.append("</svg>")
    return "\n".join(lines)


def render_markdown(
    model: ErModel,
    *,
    section: str,
    schema_names: list[str] | None,
    include_views: bool,
    include_view_dependencies: bool,
    column_mode: str,
) -> str:
    """Render a Markdown ER model document."""

    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    schema_label = ", ".join(schema_names) if schema_names else "all non-system schemas"
    mermaid_content = render_mermaid_er(model, column_mode=column_mode)

    lines = [
        "# PostgreSQL ER Model",
        "",
        f"- Generated at (UTC): `{generated_at}`",
        f"- Source section in `.env`: `{section}`",
        f"- Schema filter: `{schema_label}`",
        f"- Include views: `{include_views}`",
        f"- Include view dependencies: `{include_view_dependencies}`",
        f"- Column mode: `{column_mode}`",
        f"- Relations exported: `{len(model.relations)}`",
        f"- Foreign keys exported: `{len(model.foreign_keys)}`",
        f"- View dependency edges exported: `{len(model.view_dependencies)}`",
        "",
        "The Mermaid diagram uses sanitized entity names in the form `schema__relation`.",
        (
            "Foreign-key edges come from PostgreSQL constraints; `uses` edges come "
            "from PostgreSQL view dependencies."
            if model.foreign_keys
            else "`uses` edges come from PostgreSQL view dependencies."
        ),
        "",
        "```mermaid",
        mermaid_content,
        "```",
        "",
        "## Relation Index",
        "",
        "| Relation | Type | Columns | Primary key |",
        "|---|---|---:|---|",
    ]

    for relation in model.relations:
        primary_key = ", ".join(
            f"`{column}`" for column in relation.primary_key_columns
        )
        lines.append(
            f"| `{relation.qualified_name}` | `{relation.object_type}` | "
            f"{len(relation.columns)} | {primary_key or ''} |"
        )

    if model.foreign_keys:
        relation_by_oid = {relation.oid: relation for relation in model.relations}
        lines.extend(["", "## Foreign Keys", ""])
        lines.append("| Constraint | Source | Target |")
        lines.append("|---|---|---|")
        for foreign_key in model.foreign_keys:
            source = relation_by_oid[foreign_key.source_oid]
            target = relation_by_oid[foreign_key.target_oid]
            source_columns = ", ".join(
                f"`{column}`" for column in foreign_key.source_columns
            )
            target_columns = ", ".join(
                f"`{column}`" for column in foreign_key.target_columns
            )
            lines.append(
                f"| `{foreign_key.constraint_name}` | "
                f"`{source.qualified_name}` ({source_columns}) | "
                f"`{target.qualified_name}` ({target_columns}) |"
            )

    return "\n".join(lines)


def _parse_schema_args(values: list[str] | None) -> list[str] | None:
    if not values:
        return None

    schemas: list[str] = []
    for value in values:
        schemas.extend(schema.strip() for schema in value.split(",") if schema.strip())

    return schemas or None


def main() -> None:
    """Run the command-line ER model export."""

    parser = argparse.ArgumentParser(
        description=(
            "Export PostgreSQL relations, keys and dependencies as Mermaid Markdown and SVG."
        )
    )
    parser.add_argument(
        "--section",
        default=DEFAULT_SECTION,
        help=f"PostgreSQL section name from src/environment/.env (default: {DEFAULT_SECTION}).",
    )
    parser.add_argument(
        "--schema",
        action="append",
        default=None,
        help=(
            "Schema to export. Can be repeated or comma-separated. "
            "If omitted, all non-system schemas are exported."
        ),
    )
    parser.add_argument(
        "--exclude-views",
        action="store_true",
        help="Export tables and foreign tables only.",
    )
    parser.add_argument(
        "--no-view-dependencies",
        action="store_true",
        help="Do not add Mermaid 'uses' edges from views/materialized views to source relations.",
    )
    parser.add_argument(
        "--column-mode",
        choices=("all", "keys", "none"),
        default="keys",
        help=("Columns to include in the Mermaid and SVG diagrams. Default: keys."),
    )
    parser.add_argument(
        "--out-md",
        default=DEFAULT_OUT_MD,
        help=f"Output Markdown path (default: {DEFAULT_OUT_MD}).",
    )
    parser.add_argument(
        "--out-svg",
        default=DEFAULT_OUT_SVG,
        help=f"Output SVG path (default: {DEFAULT_OUT_SVG}).",
    )
    parser.add_argument(
        "--no-svg",
        action="store_true",
        help="Skip the standalone SVG export.",
    )

    args = parser.parse_args()
    schema_names = _parse_schema_args(args.schema)
    include_views = not args.exclude_views
    include_view_dependencies = include_views and not args.no_view_dependencies

    model = fetch_er_model(
        section=args.section,
        schema_names=schema_names,
        include_views=include_views,
        include_view_dependencies=include_view_dependencies,
    )
    markdown_content = render_markdown(
        model,
        section=args.section,
        schema_names=schema_names,
        include_views=include_views,
        include_view_dependencies=include_view_dependencies,
        column_mode=args.column_mode,
    )
    svg_content = None
    if not args.no_svg:
        svg_content = render_svg_er(model, column_mode=args.column_mode)

    out_md = Path(args.out_md)
    out_md.parent.mkdir(parents=True, exist_ok=True)

    out_md.write_text(markdown_content, encoding="utf-8", newline="\n")

    print(f"Wrote Markdown: {out_md.resolve()}")
    if svg_content is not None:
        out_svg = Path(args.out_svg)
        out_svg.parent.mkdir(parents=True, exist_ok=True)
        out_svg.write_text(svg_content, encoding="utf-8", newline="\n")
        print(f"Wrote SVG:      {out_svg.resolve()}")
    print(f"Relations exported: {len(model.relations)}")
    print(f"Foreign keys exported: {len(model.foreign_keys)}")
    print(f"View dependency edges exported: {len(model.view_dependencies)}")


if __name__ == "__main__":
    main()
