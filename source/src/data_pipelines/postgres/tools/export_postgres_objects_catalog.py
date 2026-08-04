"""Export a catalog of PostgreSQL tables, views, and materialized views."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Connection


from environment.configloader import get_postgres_engine


@dataclass
class DbObjectColumn:
    column_name: str
    data_type: str
    ordinal_position: int
    comment: str | None = None


@dataclass
class DbObject:
    schema: str
    name: str
    object_type: str
    definition: str
    comment: str | None = None
    row_count: int | None = None
    row_count_is_estimate: bool = False
    columns: list[DbObjectColumn] = field(default_factory=list)


def object_anchor(db_object: DbObject) -> str:
    """Return the explicit Markdown anchor for a database object."""

    return f"{db_object.schema}-{db_object.name}".lower().replace(" ", "-")


def quote_identifier(identifier: str) -> str:
    """Return a PostgreSQL quoted identifier."""

    return '"' + identifier.replace('"', '""') + '"'


def qualified_name(schema: str, object_name: str) -> str:
    """Return a schema-qualified PostgreSQL object name."""

    return f"{quote_identifier(schema)}.{quote_identifier(object_name)}"


def fetch_estimated_row_count(
    conn: Connection, schema_name: str, object_name: str
) -> int | None:
    """Return a fast PostgreSQL row-count estimate from relation statistics."""

    estimate_query = text(
        """
        SELECT
            CASE
                WHEN c.reltuples < 0 THEN NULL
                ELSE GREATEST(round(c.reltuples)::bigint, 0)
            END AS row_count
        FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n
          ON n.oid = c.relnamespace
        WHERE n.nspname = :schema_name
          AND c.relname = :object_name
          AND c.relkind IN ('r', 'p', 'm')
        """
    )
    value = conn.execute(
        estimate_query,
        {"schema_name": schema_name, "object_name": object_name},
    ).scalar_one_or_none()
    return int(value) if value is not None else None


def fetch_exact_row_count(conn: Connection, schema_name: str, object_name: str) -> int:
    """Return an exact row count for a relation."""

    count_query = text(
        "SELECT count(*)::bigint AS row_count "
        f"FROM {qualified_name(schema_name, object_name)}"
    )
    return int(conn.execute(count_query).scalar_one())


def fetch_db_objects(
    section: str,
    schema_filter: str | None = None,
    *,
    include_row_counts: bool = False,
    include_view_row_counts: bool = False,
    row_count_mode: str = "estimate",
) -> list[DbObject]:
    """Fetch db objects."""
    engine = get_postgres_engine(section=section)

    objects_query = text(
        """
        SELECT
                        t.table_schema AS schema_name,
                        t.table_name AS object_name,
                        'TABLE' AS object_type,
                        '' AS definition,
                        obj_description(format('%I.%I', t.table_schema, t.table_name)::regclass, 'pg_class') AS comment
                FROM information_schema.tables t
                WHERE t.table_type = 'BASE TABLE'
                    AND t.table_schema NOT IN ('pg_catalog', 'information_schema')

                UNION ALL

                SELECT
            v.table_schema AS schema_name,
            v.table_name AS object_name,
            'VIEW' AS object_type,
            pg_get_viewdef(format('%I.%I', v.table_schema, v.table_name)::regclass, true) AS definition,
            obj_description(format('%I.%I', v.table_schema, v.table_name)::regclass, 'pg_class') AS comment
        FROM information_schema.views v
        WHERE v.table_schema NOT IN ('pg_catalog', 'information_schema')

        UNION ALL

        SELECT
            m.schemaname AS schema_name,
            m.matviewname AS object_name,
            'MATERIALIZED VIEW' AS object_type,
            pg_get_viewdef(format('%I.%I', m.schemaname, m.matviewname)::regclass, true) AS definition,
            obj_description(format('%I.%I', m.schemaname, m.matviewname)::regclass, 'pg_class') AS comment
        FROM pg_matviews m
        WHERE m.schemaname NOT IN ('pg_catalog', 'information_schema')

        ORDER BY schema_name, object_type, object_name;
        """
    )

    columns_query = text(
        """
        SELECT
            a.attname AS column_name,
            pg_catalog.format_type(a.atttypid, a.atttypmod) AS data_type,
            row_number() OVER (ORDER BY a.attnum) AS ordinal_position,
            col_description(c.oid, a.attnum) AS column_comment
        FROM pg_catalog.pg_attribute a
        JOIN pg_catalog.pg_class c
          ON c.oid = a.attrelid
        JOIN pg_catalog.pg_namespace n
          ON n.oid = c.relnamespace
        WHERE n.nspname = :schema_name
          AND c.relname = :object_name
          AND c.relkind IN ('r', 'p', 'v', 'm')
          AND a.attnum > 0
          AND NOT a.attisdropped
        ORDER BY a.attnum;
        """
    )

    objects: list[DbObject] = []

    with engine.connect() as conn:
        rows = conn.execute(objects_query).mappings().all()

        for row in rows:
            schema_name = str(row["schema_name"])
            if schema_filter and schema_name != schema_filter:
                continue

            object_name = str(row["object_name"])
            object_type = str(row["object_type"])
            col_rows = (
                conn.execute(
                    columns_query,
                    {"schema_name": schema_name, "object_name": object_name},
                )
                .mappings()
                .all()
            )

            row_count = None
            row_count_is_estimate = False
            if include_row_counts and (
                object_type in {"TABLE", "MATERIALIZED VIEW"} or include_view_row_counts
            ):
                if row_count_mode == "exact" or object_type == "VIEW":
                    row_count = fetch_exact_row_count(conn, schema_name, object_name)
                else:
                    row_count = fetch_estimated_row_count(
                        conn, schema_name, object_name
                    )
                    row_count_is_estimate = row_count is not None

            cols: list[DbObjectColumn] = []
            for c in col_rows:
                cols.append(
                    DbObjectColumn(
                        column_name=str(c["column_name"]),
                        data_type=str(c["data_type"]),
                        ordinal_position=int(c["ordinal_position"]),
                        comment=str(c["column_comment"])
                        if c["column_comment"]
                        else None,
                    )
                )

            objects.append(
                DbObject(
                    schema=schema_name,
                    name=object_name,
                    object_type=object_type,
                    definition=str(row["definition"] or "").strip(),
                    comment=str(row["comment"]) if row["comment"] else None,
                    row_count=row_count,
                    row_count_is_estimate=row_count_is_estimate,
                    columns=cols,
                )
            )

    return objects


def render_markdown(
    objects: list[DbObject],
    section: str,
    schema_filter: str | None,
) -> str:
    """Handle render markdown."""
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    lines: list[str] = []
    lines.append("# PostgreSQL Object Catalog")
    lines.append("")
    lines.append(f"- Generated at (UTC): `{generated_at}`")
    lines.append(f"- Source section in `.env`: `{section}`")
    lines.append(
        f"- Schema filter: `{schema_filter if schema_filter else 'all non-system schemas'}`"
    )
    lines.append(f"- Objects found: `{len(objects)}`")
    lines.append("")
    lines.append("## Contents")

    for obj in objects:
        anchor = object_anchor(obj)
        lines.append(f"- [{obj.schema}.{obj.name} ({obj.object_type})](#{anchor})")

    lines.append("")

    for obj in objects:
        lines.append(f'<a id="{object_anchor(obj)}"></a>')
        lines.append("")
        lines.append(f"## {obj.schema}.{obj.name}")
        lines.append("")
        lines.append(f"- Type: `{obj.object_type}`")
        lines.append(f"- Columns: `{len(obj.columns)}`")
        if obj.row_count is not None:
            suffix = " (estimated)" if obj.row_count_is_estimate else ""
            lines.append(f"- Rows: `{obj.row_count}`{suffix}")
        if obj.comment:
            lines.append(f"- Comment: {obj.comment}")
        lines.append("")
        lines.append("### Columns")
        lines.append("")
        lines.append("| # | Column | Type | Comment |")
        lines.append("|---:|---|---|---|")

        for col in obj.columns:
            comment_text = col.comment if col.comment else ""
            lines.append(
                f"| {col.ordinal_position} | `{col.column_name}` | `{col.data_type}` | {comment_text} |"
            )

        lines.append("")
        lines.append("### Definition")
        lines.append("")
        lines.append("```sql")
        lines.append(
            obj.definition or "-- no SQL definition exported for TABLE objects"
        )
        lines.append("```")
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    """Run the module command-line workflow."""
    parser = argparse.ArgumentParser(
        description="Export PostgreSQL tables, views and materialized views with columns/types to Markdown."
    )
    parser.add_argument(
        "--section",
        default="local PostgreSQL powerplant_unavailability",
        help="PostgreSQL section name from src/environment/.env (default: local PostgreSQL powerplant_unavailability).",
    )
    parser.add_argument(
        "--schema",
        default=None,
        help="Optional schema filter (e.g. entsoe). If omitted, all non-system schemas are exported.",
    )
    parser.add_argument(
        "--out-md",
        default="docs/database/postgres_objects_catalog.md",
        help="Output Markdown path (default: docs/database/postgres_objects_catalog.md).",
    )
    parser.add_argument(
        "--include-row-counts",
        action="store_true",
        help="Include row counts for tables and materialized views. Defaults to fast PostgreSQL estimates.",
    )
    parser.add_argument(
        "--include-view-row-counts",
        action="store_true",
        help="Also include exact row counts for normal views. This can be slow.",
    )
    parser.add_argument(
        "--row-count-mode",
        choices=("estimate", "exact"),
        default="estimate",
        help="Use fast PostgreSQL estimates or exact count(*) for tables/materialized views.",
    )

    args = parser.parse_args()

    objects = fetch_db_objects(
        section=args.section,
        schema_filter=args.schema,
        include_row_counts=args.include_row_counts or args.include_view_row_counts,
        include_view_row_counts=args.include_view_row_counts,
        row_count_mode=args.row_count_mode,
    )

    md_content = render_markdown(
        objects, section=args.section, schema_filter=args.schema
    )

    out_md = Path(args.out_md)

    out_md.parent.mkdir(parents=True, exist_ok=True)

    out_md.write_text(md_content, encoding="utf-8", newline="\n")

    print(f"Wrote Markdown: {out_md.resolve()}")
    print(f"Objects exported: {len(objects)}")


if __name__ == "__main__":
    main()
