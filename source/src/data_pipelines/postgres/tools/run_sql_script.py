"""Run a project SQL script against the configured PostgreSQL database."""

from __future__ import annotations

import argparse
from contextlib import redirect_stderr
from contextlib import redirect_stdout
from pathlib import Path
import re
import traceback
from typing import Sequence

from sqlalchemy import create_engine


from environment.configloader import get_postgres_url


BLOCK_START_PATTERN = re.compile(
    r"^-- (analytics|entsoe|geo|market|open_meteo|pegel_online|ref|smard)"
    r"\.[A-Za-z0-9_]+",
)


def split_sql_blocks(sql_text: str) -> list[tuple[str, str]]:
    """Split a SQL script into helper SQL and named table blocks."""
    lines = sql_text.splitlines(keepends=True)
    blocks: list[tuple[str, str]] = []
    current_name = "helpers"
    current_lines: list[str] = []

    for line in lines:
        if BLOCK_START_PATTERN.match(line):
            if current_lines:
                blocks.append((current_name, "".join(current_lines).strip()))
            current_name = line.removeprefix("-- ").strip().rstrip(".")
            current_lines = [line]
            continue

        current_lines.append(line)

    if current_lines:
        blocks.append((current_name, "".join(current_lines).strip()))

    return [(name, block) for name, block in blocks if block]


def select_sql_blocks(
    blocks: list[tuple[str, str]],
    *,
    max_blocks: int | None = None,
    block_names: Sequence[str] | None = None,
) -> list[tuple[str, str]]:
    """Select an ordered subset of parsed SQL blocks."""

    if max_blocks is not None and block_names:
        raise ValueError("max_blocks and block_names are mutually exclusive.")
    if block_names:
        requested_names = tuple(dict.fromkeys(block_names))
        available_names = {name for name, _sql in blocks}
        missing_names = [
            name for name in requested_names if name not in available_names
        ]
        if missing_names:
            raise ValueError(
                "Unknown SQL block(s): "
                + ", ".join(missing_names)
                + ". Available blocks: "
                + ", ".join(name for name, _sql in blocks)
            )
        requested_set = set(requested_names)
        return [block for block in blocks if block[0] in requested_set]
    if max_blocks is not None:
        return blocks[:max_blocks]
    return blocks


def run_sql_script(
    sql_path: Path,
    *,
    section: str,
    max_blocks: int | None = None,
    block_names: Sequence[str] | None = None,
    full_source_audit: bool = False,
) -> None:
    """Execute SQL blocks sequentially on one PostgreSQL session."""
    sql_text = sql_path.read_text(encoding="utf-8")
    blocks = select_sql_blocks(
        split_sql_blocks(sql_text),
        max_blocks=max_blocks,
        block_names=block_names,
    )

    engine = create_engine(
        get_postgres_url(section=section),
        connect_args={"connect_timeout": 5, "application_name": "run_sql_script"},
    )

    raw_connection = engine.raw_connection()
    try:
        dbapi_connection = raw_connection.driver_connection
        dbapi_connection.autocommit = True
        cursor = dbapi_connection.cursor()
        if full_source_audit:
            cursor.execute("SET pipeline.full_source_audit = 'on'")
        for index, (name, block) in enumerate(blocks, start=1):
            print(f"[{index}/{len(blocks)}] START {name}", flush=True)
            cursor.execute(block)
            notices = getattr(dbapi_connection, "notices", [])
            for notice in notices:
                print(notice.rstrip(), flush=True)
            notices.clear()
            print(f"[{index}/{len(blocks)}] DONE  {name}", flush=True)
    finally:
        raw_connection.close()
        engine.dispose()


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "sql_path", type=Path, help="Path to the SQL script to execute."
    )
    parser.add_argument(
        "--section",
        default="local PostgreSQL powerplant_unavailability",
        help="PostgreSQL config section to use.",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        help="Optional file that receives stdout and stderr from the runner.",
    )
    parser.add_argument(
        "--max-blocks",
        type=int,
        help="Optional number of parsed SQL blocks to execute, useful for smoke tests.",
    )
    parser.add_argument(
        "--block",
        dest="block_names",
        action="append",
        help=(
            "Execute only the named SQL block; repeat to select multiple blocks "
            "in their file order."
        ),
    )
    parser.add_argument(
        "--full-source-audit",
        action="store_true",
        help="Enable the exhaustive read-only model-source audit for this session.",
    )
    args = parser.parse_args(argv)
    if args.max_blocks is not None and args.block_names:
        parser.error("--max-blocks cannot be combined with --block.")
    return args


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    if args.log_file is None:
        run_sql_script(
            args.sql_path,
            section=args.section,
            max_blocks=args.max_blocks,
            block_names=args.block_names,
            full_source_audit=args.full_source_audit,
        )
        return

    args.log_file.parent.mkdir(parents=True, exist_ok=True)
    with args.log_file.open("a", encoding="utf-8") as log_file:
        with redirect_stdout(log_file), redirect_stderr(log_file):
            print(f"Logging SQL run to {args.log_file}", flush=True)
            try:
                run_sql_script(
                    args.sql_path,
                    section=args.section,
                    max_blocks=args.max_blocks,
                    block_names=args.block_names,
                    full_source_audit=args.full_source_audit,
                )
            except Exception:
                traceback.print_exc()
                raise SystemExit(1) from None


if __name__ == "__main__":
    main()
