"""Data pipeline workflow for import allocated eic codes."""

from __future__ import annotations


from pathlib import Path
import xml.etree.ElementTree as ET
from collections.abc import Iterator

import pandas as pd
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import Engine


from environment.configloader import get_postgres_engine
from database.postgres_relations import (
    dataframe_to_sql_on_conflict_do_nothing,
    inspector_get_columns,
    inspector_has_table,
)
from database.table_refresh import replace_table_rows


ENTSOE_EIC_NS = "urn:iec62325.351:tc57wg16:451-n:eicdocument:1:2"
EIC_DOCUMENT_TAG = f"{{{ENTSOE_EIC_NS}}}EICCode_MarketDocument"
TARGET_TABLE_NAME = "entsoe.allocated_eic_codes"
DEFAULT_XML_RELATIVE_PATH = Path("data") / "entsoe" / "allocated-eic-codes.xml"
TABLE_PROVISIONING_HINT = (
    "Run src/data_pipelines/postgres/source_preparation/"
    "bootstrap_entsoe_source_tables.sql before the allocated-EIC import."
)
TARGET_COLUMNS = (
    "mRID",
    "docStatus.value",
    "attributeInstanceComponent.attribute",
    "long_Names.name",
    "display_Names.name",
    "lastRequest_DateAndOrTime.date",
    "deactivationRequested_DateAndOrTime.date",
    "eICCode_MarketParticipant.streetAddress.townDetail",
    "eICCode_MarketParticipant.vATCode_Names.name",
    "eICCode_MarketParticipant.aCERCode_Names.name",
    "description",
    "eICResponsible_MarketParticipant.mRID",
    "Function_Names.name",
    "eICParent_MarketDocument.mRID",
)


def _strip_namespace(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def _add_value(record: dict[str, str | None], key: str, value: str | None) -> None:
    if key not in record:
        record[key] = value
        return

    # Multiple values for the same XML path are concatenated instead of overwritten.
    current = record[key]
    if current in (None, ""):
        record[key] = value
    elif value not in (None, ""):
        record[key] = f"{current} | {value}"


def _flatten_element(
    element: ET.Element,
    record: dict[str, str | None],
    parent_path: str = "",
) -> None:
    for attr_name, attr_value in element.attrib.items():
        key = f"{parent_path}@{attr_name}" if parent_path else f"@{attr_name}"
        _add_value(record, key, attr_value)

    children = list(element)
    if not children:
        text = (element.text or "").strip()
        _add_value(record, parent_path, text if text else None)
        return

    for child in children:
        child_name = _strip_namespace(child.tag)
        child_path = f"{parent_path}.{child_name}" if parent_path else child_name
        _flatten_element(child, record, child_path)


def _iter_eic_records(xml_path: Path) -> Iterator[dict[str, str | None]]:
    context = ET.iterparse(xml_path, events=("start", "end"))
    _, root = next(context)

    for event, element in context:
        if event == "end" and element.tag == EIC_DOCUMENT_TAG:
            record: dict[str, str | None] = {}
            _flatten_element(element, record)
            yield record
            element.clear()
            root.clear()


def _validate_exact_columns(
    df: pd.DataFrame,
    *,
    source_label: str,
) -> None:
    actual_columns = tuple(str(column) for column in df.columns)
    if actual_columns == TARGET_COLUMNS:
        return

    missing_columns = [
        column for column in TARGET_COLUMNS if column not in actual_columns
    ]
    unexpected_columns = [
        column for column in actual_columns if column not in TARGET_COLUMNS
    ]
    raise ValueError(
        f"{source_label} does not match the exact ordered allocated-EIC "
        f"14-column contract. Missing columns: {missing_columns}; unexpected "
        f"columns: {unexpected_columns}; column order must also match exactly."
    )


def _validate_exact_target_columns(engine: Engine, table_name: str) -> None:
    inspector = inspect(engine)
    if not inspector_has_table(inspector, table_name):
        raise ValueError(
            f"Target table does not exist: {table_name}. {TABLE_PROVISIONING_HINT}"
        )

    actual_columns = tuple(
        str(column["name"]) for column in inspector_get_columns(inspector, table_name)
    )
    if actual_columns != TARGET_COLUMNS:
        raise ValueError(
            f"Target table {table_name} does not match the exact ordered "
            f"allocated-EIC 14-column contract. Found columns: "
            f"{actual_columns}. {TABLE_PROVISIONING_HINT}"
        )


def _refresh_table_data(engine: Engine, df: pd.DataFrame, table_name: str) -> None:
    _validate_exact_columns(df, source_label="allocated-EIC import frame")
    _validate_exact_target_columns(engine, table_name)
    replace_table_rows(engine, df, table_name)


def load_allocated_eic_codes(xml_path: str | Path | None = None) -> pd.DataFrame:
    """Load ENTSOE allocated EIC codes XML into a pandas DataFrame."""
    if xml_path is None:
        project_root = Path(__file__).resolve().parents[3]
        xml_path = project_root / DEFAULT_XML_RELATIVE_PATH

    xml_path = Path(xml_path)
    if not xml_path.exists():
        raise FileNotFoundError(f"XML file not found: {xml_path}")

    df = pd.DataFrame.from_records(_iter_eic_records(xml_path))
    if "mRID" not in df.columns:
        raise KeyError("Column 'mRID' not found in parsed XML records.")
    _validate_exact_columns(df, source_label=xml_path.name)

    df = df[df["mRID"].astype(str).str.startswith("11W", na=False)].reset_index(
        drop=True
    )
    return df.loc[:, list(TARGET_COLUMNS)]


def write_allocated_eic_codes_to_rawdb(
    df: pd.DataFrame,
    db_url: str | None = None,
    table_name: str = TARGET_TABLE_NAME,
    if_exists: str = "replace",
) -> None:
    """Write the DataFrame into the configured raw database."""
    if db_url is None:
        engine = get_postgres_engine()
    else:
        engine = create_engine(db_url)

    _validate_exact_columns(df, source_label="allocated-EIC write frame")
    if if_exists == "replace":
        _refresh_table_data(engine, df, table_name)
        return

    if if_exists == "append":
        _validate_exact_target_columns(engine, table_name)
        dataframe_to_sql_on_conflict_do_nothing(df, table_name, con=engine)
        return

    raise ValueError(f"Unsupported if_exists value: {if_exists!r}")


def main() -> None:
    """Import allocated ENTSO-E EIC codes into the configured raw database."""
    eic_df = load_allocated_eic_codes()
    write_allocated_eic_codes_to_rawdb(eic_df)
    print(f"Loaded rows: {len(eic_df):,}")
    print(f"Written to configured database table: {TARGET_TABLE_NAME}")


if __name__ == "__main__":
    main()
