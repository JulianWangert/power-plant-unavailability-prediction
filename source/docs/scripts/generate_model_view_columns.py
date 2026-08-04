"""Generate compact and full documentation of the ML model-view column definitions."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = PROJECT_ROOT.parent
DEFAULT_OUTPUT_PATH = WORKSPACE_ROOT / "Thesis" / "appendix" / "model_view_columns.md"
DEFAULT_TEX_OUTPUT_PATH = (
    WORKSPACE_ROOT / "Thesis" / "appendix" / "model_view_columns.tex"
)
SQL_DIR = PROJECT_ROOT / "src" / "data_pipelines" / "postgres" / "model_views"


@dataclass(frozen=True)
class ViewSpec:
    """Final model view represented in the appendix."""

    view_name: str
    sql_file: Path
    purpose: str


@dataclass(frozen=True)
class ColumnInfo:
    """One selected output column in source order."""

    index: int
    name: str
    category: str
    role: str
    description: str


@dataclass(frozen=True)
class ViewDocument:
    """Documented columns for one final model view."""

    spec: ViewSpec
    columns: list[ColumnInfo]


VIEW_SPECS = (
    ViewSpec(
        view_name="ml.known_at_t",
        sql_file=SQL_DIR / "v_model_information_sets.sql",
        purpose=(
            "The technical name identifies a release-time-unverified retrospective "
            "valid-time grid; it does not establish that every source value was "
            "historically available at t. Source-specific publication delays and "
            "revisions and historical forecast issue or run times are not "
            "reconstructed. The view retains explicitly named forecast-weather "
            "valid-time leads through 168 hours under the retrospective backcast "
            "convention while excluding later-realised observed values. "
            "The model view requires 8,760 consecutive outage-history support hours, "
            "at least 8,760 hours since commissioning when that date is known, "
            "complete target windows, and valid lifecycle boundaries."
        ),
    ),
    ViewSpec(
        view_name="ml.known_at_t_smard",
        sql_file=SQL_DIR / "v_model_information_sets.sql",
        purpose=(
            "SMARD-enhanced version of the same release-time-unverified retrospective "
            "valid-time profile. It retains the known-at-t "
            "predictors, adds 10 plant-generation predictors, and exposes the "
            "non-feature resource_group_id used to keep resources sharing one SMARD "
            "series in the same split partition. Rows require complete current, "
            "lagged, and rolling SMARD support."
        ),
    ),
    ViewSpec(
        view_name="ml.known_futures",
        sql_file=SQL_DIR / "v_model_information_sets.sql",
        purpose=(
            "Deliberately leakage-permitting and non-operational retrospective "
            "sensitivity grid. Relative to ml.known_at_t on the same eligibility "
            "and targets, it retains 287 later-realised predictors: 11 observed "
            "full-day weather aggregates plus 276 observed lead, next-window, or "
            "future-delta markers."
        ),
    ),
    ViewSpec(
        view_name="ml.known_futures_smard",
        sql_file=SQL_DIR / "v_model_information_sets.sql",
        purpose=(
            "SMARD-enhanced version of the deliberately leakage-permitting, "
            "non-operational look-ahead sensitivity. It retains the same "
            "287 later-realised predictors, adds 10 plant-generation predictors, "
            "and exposes the non-feature resource_group_id used to keep resources "
            "sharing one SMARD series in the same split partition. Rows require "
            "complete current, lagged, and rolling SMARD support."
        ),
    ),
)

THESIS_LATEX_VIEW_NAMES = (
    "ml.known_at_t",
    "ml.known_at_t_smard",
    "ml.known_futures",
    "ml.known_futures_smard",
)

OBSERVED_FULL_DAY_WEATHER_COLUMNS = frozenset(
    {
        "daily_et0_fao_evapotranspiration",
        "daily_precipitation_sum",
        "daily_rain_sum",
        "daily_shortwave_radiation_sum",
        "daily_snowfall_sum",
        "daily_sunshine_duration",
        "daily_temperature_2m_max",
        "daily_temperature_2m_mean",
        "daily_temperature_2m_min",
        "daily_weather_code",
        "daily_wind_speed_10m_max",
    }
)

CATEGORY_ORDER = (
    "Row identity",
    "Split-group metadata",
    "Plant and gauge metadata",
    "Availability and outage state",
    "Hydrology",
    "Weather",
    "System, load, and price context",
    "SMARD plant generation",
    "Calendar",
    "Targets",
    "Other",
)

CATEGORY_SUMMARIES = {
    "Row identity": "Resource and hourly timestamp keys defining the model grain.",
    "Split-group metadata": (
        "Non-feature grouping metadata used only to keep shared SMARD series "
        "within one split partition."
    ),
    "Plant and gauge metadata": "Static plant location, federal state, assigned gauge and station distance.",
    "Availability and outage state": "Current and past-only outage-state and history features; event-capacity fields are excluded.",
    "Hydrology": "Water-level values and hydrological dynamics.",
    "Weather": "Hourly and daily weather variables joined to each resource timestamp.",
    "System, load, and price context": "Generation, load, renewable forecast, price and balancing-system context.",
    "SMARD plant generation": (
        "Current, lagged, rolling and change features derived from matched "
        "plant-level generation."
    ),
    "Calendar": "Public-holiday flags and deterministic cyclic time encodings.",
    "Targets": "Supervised outage-start or outage-active labels.",
    "Other": "Columns that do not match one of the main conceptual groups.",
}

ROLE_FAMILY_ORDER = (
    "Row keys",
    "Non-feature metadata",
    "Static context",
    "Current/base predictors",
    "Calendar encodings",
    "Lagged predictors",
    "Trailing-window aggregates",
    "Previous-window aggregates",
    "Lead variables",
    "Future-window aggregates",
    "Change features",
    "Change flags",
    "Supervised labels",
)

ROLE_FAMILY_SUMMARIES = {
    "Row keys": "Identifiers for resource-level hourly observations.",
    "Non-feature metadata": (
        "Grouping metadata carried for split construction but excluded from the "
        "learned feature vector."
    ),
    "Static context": "Plant and gauge metadata that do not vary by timestamp.",
    "Current/base predictors": "Context observed or selected for the row timestamp.",
    "Calendar encodings": "Deterministic time and holiday indicators available for any timestamp.",
    "Lagged predictors": "Past values shifted by fixed lags such as 1h, 24h and 7d.",
    "Trailing-window aggregates": "Rolling aggregates over windows ending at the row timestamp.",
    "Previous-window aggregates": "Explicit previous-window summaries used mainly for outage history.",
    "Lead variables": (
        "Forward-shifted point values. Forecast-weather leads belong to the "
        "release-time-unverified retrospective valid-time profile; observed leads are "
        "restricted to retrospective analytics."
    ),
    "Future-window aggregates": "Next-window summaries used only for retrospective analytics.",
    "Change features": "Deltas over previous, trailing or future windows.",
    "Change flags": "Indicators for changed categorical or state values.",
    "Supervised labels": "Target columns derived from future outage windows.",
}

SPECIFIC_DESCRIPTIONS = {
    "resource_eic": "Unique power-plant resource identifier used as the plant key.",
    "resource_group_id": (
        "Non-feature split group derived from the confirmed SMARD plant; resources "
        "sharing one generation series remain in the same split partition."
    ),
    "timestamp": "Hourly observation timestamp at the model-view grain.",
    "lat": "Power-plant latitude used as spatial context.",
    "lon": "Power-plant longitude used as spatial context.",
    "state": "German federal state of the matched power plant.",
    "nearest_station_number": "Identifier of the assigned PegelOnline gauge station.",
    "distance_to_station_km": "Distance between the power plant and assigned gauge station in kilometres.",
    "psr_type": "ENTSO-E production-source type used as categorical plant-type context.",
    "nominal_power_mw": "Plant-level net nominal capacity in MW from the time-invariant OPSD metadata contract.",
    "asset_age_years": "Plant age in years at the row timestamp, derived from the best available commissioning date.",
    "unplanned_outage": "End-stamped unplanned-outage state for the completed source interval ending at the row timestamp.",
    "pegel_wert": "Current water level at the assigned gauge station.",
    "pegel_wert_station_causal_zscore": "Current water-level anomaly relative to the same station's strictly preceding expanding mean and standard deviation.",
    "pegel_relativer_rang": "Current water level expressed as relative rank within the gauge reference distribution.",
    "monthly_quantile_class": "Monthly water-level quantile class for the assigned gauge.",
    "overall_quantile_class": "Overall water-level quantile class for the assigned gauge.",
    "is_holiday": "German public-holiday indicator for the timestamp date.",
    "hours_since_last_unplanned_outage_start": "Hours since the most recent strictly preceding unplanned-outage start.",
    "hours_since_last_unplanned_outage_end": "Hours since the most recent strictly preceding unplanned-outage end.",
    "day_ahead_residual_load_share": "Day-ahead residual-load forecast divided by the day-ahead total-load forecast.",
    "smard_generation_mw": "Current plant-level SMARD generation in MW.",
}

AGGREGATION_LABELS = {
    "avg": "Average",
    "min": "Minimum",
    "max": "Maximum",
    "stddev": "Standard deviation",
    "sum": "Sum",
    "count": "Count",
    "ratio": "Ratio",
}

TIME_FEATURES = {
    "step_of_day",
    "day_of_week",
    "day_of_year",
    "week_of_year",
    "month_of_year",
    "quarter_of_year",
    "is_weekend",
    "is_winter",
    "is_summer",
    "hour_sin",
    "hour_cos",
    "dow_sin",
    "dow_cos",
    "doy_sin",
    "doy_cos",
    "month_sin",
    "month_cos",
}

STATIC_COLUMNS = {
    "resource_eic",
    "lat",
    "lon",
    "state",
    "nearest_station_number",
    "distance_to_station_km",
    "psr_type",
    "nominal_power_mw",
    "asset_age_years",
}

NON_FEATURE_COLUMNS = {"timestamp", "resource_group_id"}


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(
        description="Generate appendix files listing ML model-view columns."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Markdown file to write.",
    )
    parser.add_argument(
        "--tex-output",
        type=Path,
        default=DEFAULT_TEX_OUTPUT_PATH,
        help="LaTeX appendix file to write.",
    )
    parser.add_argument(
        "--print",
        action="store_true",
        dest="print_to_stdout",
        help="Also print the generated Markdown to stdout.",
    )
    return parser.parse_args()


def _is_word_boundary(text: str, start: int, end: int) -> bool:
    before = text[start - 1] if start > 0 else " "
    after = text[end] if end < len(text) else " "
    return not (before.isalnum() or before == "_") and not (
        after.isalnum() or after == "_"
    )


def _strip_sql_comments(text: str) -> str:
    """Remove SQL comments while preserving quoted string and identifier contents."""
    output: list[str] = []
    in_single_quote = False
    in_double_quote = False
    index = 0
    while index < len(text):
        char = text[index]
        next_char = text[index + 1] if index + 1 < len(text) else ""

        if in_single_quote:
            output.append(char)
            if char == "'" and next_char == "'":
                output.append(next_char)
                index += 2
                continue
            if char == "'":
                in_single_quote = False
            index += 1
            continue

        if in_double_quote:
            output.append(char)
            if char == '"' and next_char == '"':
                output.append(next_char)
                index += 2
                continue
            if char == '"':
                in_double_quote = False
            index += 1
            continue

        if char == "'":
            in_single_quote = True
            output.append(char)
            index += 1
            continue
        if char == '"':
            in_double_quote = True
            output.append(char)
            index += 1
            continue
        if char == "-" and next_char == "-":
            index += 2
            while index < len(text) and text[index] not in "\r\n":
                index += 1
            output.append("\n")
            if (
                index < len(text)
                and text[index] == "\r"
                and index + 1 < len(text)
                and text[index + 1] == "\n"
            ):
                index += 2
            elif index < len(text):
                index += 1
            continue
        if char == "/" and next_char == "*":
            index += 2
            while index + 1 < len(text) and text[index : index + 2] != "*/":
                if text[index] in "\r\n":
                    output.append("\n")
                index += 1
            if index + 1 >= len(text):
                raise ValueError("Unterminated SQL block comment.")
            index += 2
            output.append(" ")
            continue

        output.append(char)
        index += 1

    return "".join(output)


def _find_top_level_keyword(text: str, keyword: str) -> int:
    """Return the first top-level keyword position outside strings and parentheses."""

    keyword_upper = keyword.upper()
    in_single_quote = False
    in_double_quote = False
    depth = 0
    index = 0
    while index < len(text):
        char = text[index]
        next_char = text[index + 1] if index + 1 < len(text) else ""

        if in_single_quote:
            if char == "'" and next_char == "'":
                index += 2
                continue
            if char == "'":
                in_single_quote = False
            index += 1
            continue

        if in_double_quote:
            if char == '"' and next_char == '"':
                index += 2
                continue
            if char == '"':
                in_double_quote = False
            index += 1
            continue

        if char == "'":
            in_single_quote = True
            index += 1
            continue
        if char == '"':
            in_double_quote = True
            index += 1
            continue
        if char == "(":
            depth += 1
            index += 1
            continue
        if char == ")":
            depth = max(0, depth - 1)
            index += 1
            continue

        end = index + len(keyword_upper)
        if (
            depth == 0
            and text[index:end].upper() == keyword_upper
            and _is_word_boundary(text, index, end)
        ):
            return index

        index += 1

    raise ValueError(f"Could not find top-level keyword {keyword!r}.")


def _split_top_level_commas(text: str) -> list[str]:
    """Split a SQL select list on top-level commas."""

    items: list[str] = []
    start = 0
    in_single_quote = False
    in_double_quote = False
    depth = 0
    index = 0
    while index < len(text):
        char = text[index]
        next_char = text[index + 1] if index + 1 < len(text) else ""

        if in_single_quote:
            if char == "'" and next_char == "'":
                index += 2
                continue
            if char == "'":
                in_single_quote = False
            index += 1
            continue

        if in_double_quote:
            if char == '"' and next_char == '"':
                index += 2
                continue
            if char == '"':
                in_double_quote = False
            index += 1
            continue

        if char == "'":
            in_single_quote = True
        elif char == '"':
            in_double_quote = True
        elif char == "(":
            depth += 1
        elif char == ")":
            depth = max(0, depth - 1)
        elif char == "," and depth == 0:
            item = text[start:index].strip()
            if item:
                items.append(item)
            start = index + 1
        index += 1

    item = text[start:].strip()
    if item:
        items.append(item)
    return items


def _extract_column_name(select_item: str) -> str:
    alias_match = re.search(r'\bAS\s+"([^"]+)"\s*$', select_item, flags=re.IGNORECASE)
    if alias_match:
        return alias_match.group(1)

    quoted_identifiers = re.findall(r'"([^"]+)"', select_item)
    if quoted_identifiers:
        return quoted_identifiers[-1]

    unquoted_match = re.search(r"\bAS\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*$", select_item)
    if unquoted_match:
        return unquoted_match.group(1)

    stripped = select_item.strip()
    if re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", stripped):
        return stripped
    qualified_match = re.fullmatch(
        r"[a-zA-Z_][a-zA-Z0-9_]*\.([a-zA-Z_][a-zA-Z0-9_]*)",
        stripped,
    )
    if qualified_match:
        return qualified_match.group(1)

    raise ValueError(f"Could not extract output column from SELECT item: {select_item}")


def _matches_sql_like_pattern(
    value: str,
    pattern: str,
    *,
    escape: str = "\\",
) -> bool:
    """Return whether a value matches a PostgreSQL LIKE pattern."""

    regex_parts: list[str] = []
    escaped = False
    for character in pattern:
        if escaped:
            regex_parts.append(re.escape(character))
            escaped = False
        elif character == escape:
            escaped = True
        elif character == "%":
            regex_parts.append(".*")
        elif character == "_":
            regex_parts.append(".")
        else:
            regex_parts.append(re.escape(character))
    if escaped:
        regex_parts.append(re.escape(escape))
    return re.fullmatch("".join(regex_parts), value) is not None


def _dynamic_projection_exclusions(
    sql_text: str,
    *,
    statement_start: int,
) -> tuple[set[str], tuple[str, ...]]:
    """Extract pg_attribute exclusions for a dynamic view projection."""

    block_start = sql_text.rfind("DO $$", 0, statement_start)
    block_end = sql_text.find("END $$;", statement_start)
    if block_start < 0 or block_end < 0:
        raise ValueError(
            "Dynamic CREATE VIEW projection must be enclosed in a DO $$ block."
        )
    block = sql_text[block_start:block_end]

    excluded_columns: set[str] = set()
    not_in_match = re.search(
        r"attribute\.attname\s+NOT\s+IN\s*\((?P<values>.*?)\)",
        block,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not_in_match is not None:
        excluded_columns.update(
            value.replace("''", "'")
            for value in re.findall(r"'((?:''|[^'])*)'", not_in_match.group("values"))
        )

    excluded_like_patterns = tuple(
        value.replace("''", "'")
        for value in re.findall(
            r"attribute\.attname\s+NOT\s+LIKE\s+'((?:''|[^'])*)'",
            block,
            flags=re.IGNORECASE,
        )
    )
    return excluded_columns, excluded_like_patterns


def extract_view_columns(sql_file: Path, source_view: str) -> list[str]:
    """Extract output columns from a CREATE VIEW SELECT list."""

    sql_text = _strip_sql_comments(sql_file.read_text(encoding="utf-8"))
    pattern = re.compile(
        rf"CREATE\s+(?:MATERIALIZED\s+)?VIEW\s+{re.escape(source_view)}\s+AS\s+SELECT\s+",
        flags=re.IGNORECASE,
    )
    match = pattern.search(sql_text)
    if match is None:
        raise ValueError(
            f"Could not find CREATE VIEW statement for {source_view} in {sql_file}."
        )

    select_and_after = sql_text[match.end() :]
    from_index = _find_top_level_keyword(select_and_after, "FROM")
    select_list = select_and_after[:from_index]
    projection = select_list.strip()
    if projection in {"*", "%s"}:
        source_match = re.match(
            r"FROM\s+([a-zA-Z_][a-zA-Z0-9_]*\.[a-zA-Z_][a-zA-Z0-9_]*)",
            select_and_after[from_index:],
            flags=re.IGNORECASE,
        )
        if source_match is None:
            raise ValueError(f"Could not resolve SELECT * source for {source_view}.")
        resolved_source_view = source_match.group(1)
        if resolved_source_view.lower() == source_view.lower():
            raise ValueError(f"Recursive SELECT * contract for {source_view}.")
        source_columns = extract_view_columns(sql_file, resolved_source_view)
        if projection == "*":
            return source_columns

        excluded_columns, excluded_like_patterns = _dynamic_projection_exclusions(
            sql_text,
            statement_start=match.start(),
        )
        return [
            column
            for column in source_columns
            if column not in excluded_columns
            and not any(
                _matches_sql_like_pattern(column, pattern)
                for pattern in excluded_like_patterns
            )
        ]
    columns: list[str] = []
    from_clause = select_and_after[from_index:]
    for item in _split_top_level_commas(select_list):
        qualified_star = re.fullmatch(
            r"(?P<alias>[a-zA-Z_][a-zA-Z0-9_]*)\.\*",
            item.strip(),
        )
        if qualified_star is None:
            columns.append(_extract_column_name(item))
            continue

        alias = qualified_star.group("alias")
        source_match = re.search(
            rf"\b(?:FROM|JOIN)\s+"
            rf"(?P<relation>[a-zA-Z_][a-zA-Z0-9_]*\."
            rf"[a-zA-Z_][a-zA-Z0-9_]*)\s+(?:AS\s+)?{re.escape(alias)}\b",
            from_clause,
            flags=re.IGNORECASE,
        )
        if source_match is None:
            raise ValueError(
                f"Could not resolve qualified star {item.strip()} for {source_view}."
            )
        resolved_source_view = source_match.group("relation")
        if resolved_source_view.lower() == source_view.lower():
            raise ValueError(f"Recursive qualified-star contract for {source_view}.")
        columns.extend(extract_view_columns(sql_file, resolved_source_view))
    return columns


def classify_column(column: str) -> str:
    """Map one column name to a conceptual feature group."""

    if column.startswith("new_unplanned_outage_start_next_") or column.startswith(
        "unplanned_outage_active_next_"
    ):
        return "Targets"
    if column == "resource_group_id":
        return "Split-group metadata"
    if column in {"resource_eic", "timestamp"}:
        return "Row identity"
    if column in STATIC_COLUMNS:
        return "Plant and gauge metadata"
    if column in TIME_FEATURES or column.endswith(("_sin", "_cos")):
        return "Calendar"
    if column.startswith("pegel_") or column in {
        "monthly_quantile_class",
        "overall_quantile_class",
    }:
        return "Hydrology"
    if column.startswith(("hourly_", "daily_", "forecast_hourly_", "forecast_daily_")):
        return "Weather"
    if column.startswith("smard_generation_"):
        return "SMARD plant generation"
    if column.startswith(
        (
            "available_mw",
            "unplanned_outage",
            "hours_since_last_unplanned_outage",
            "ramping_speed",
        )
    ):
        return "Availability and outage state"
    if column.startswith(
        (
            "actual_generation_",
            "day_ahead_load_",
            "day_ahead_solar_",
            "day_ahead_wind_",
            "day_ahead_residual_load_",
            "week_ahead_load_",
            "day_ahead_price_",
            "rebap_",
            "nrv_",
        )
    ):
        return "System, load, and price context"
    if column == "is_holiday":
        return "Calendar"
    return "Other"


def _format_window(raw_window: str) -> str:
    number_match = re.fullmatch(r"(\d+)([hd])", raw_window)
    if not number_match:
        return raw_window

    value = number_match.group(1)
    unit = "hour" if number_match.group(2) == "h" else "day"
    suffix = "" if value == "1" else "s"
    return f"{value} {unit}{suffix}"


def _format_horizon_bucket(raw_bucket: str) -> str:
    return raw_bucket.replace("_", "-")


def _operation(column: str) -> tuple[str, str, str] | None:
    patterns = (
        (r"(.+)_lag_(\d+[hd])$", "lag", ""),
        (r"(.+)_lead_(\d+[hd])$", "lead", ""),
        (
            r"(.+)_(avg|min|max|stddev|sum|count|ratio)_prev_(\d+[hd])$",
            "previous_window",
            "",
        ),
        (
            r"(.+)_(avg|min|max|stddev|sum|count|ratio)_next_(\d+[hd])$",
            "future_window",
            "",
        ),
        (
            r"(.+)_(avg|min|max|stddev|sum|count|ratio)_(\d+[hd])$",
            "trailing_window",
            "",
        ),
        (r"(.+)_delta_prev_(\d+[hd])$", "previous_delta", ""),
        (r"(.+)_delta_next_(\d+[hd])$", "future_delta", ""),
        (r"(.+)_delta_(\d+[hd])$", "delta", ""),
        (r"(.+)_changed_(\d+[hd])$", "changed", ""),
    )

    for pattern, operation, _ in patterns:
        match = re.fullmatch(pattern, column)
        if not match:
            continue
        if operation in {"previous_window", "future_window", "trailing_window"}:
            base, aggregation, window = match.groups()
            return operation, base, f"{aggregation}:{window}"
        base, window = match.groups()
        return operation, base, window

    return None


def _humanize_base(column: str) -> str:
    replacements = {
        "resource_eic": "resource identifier",
        "pegel_wert": "water level",
        "available_mw_percent": "available capacity share",
        "available_mw": "available capacity",
        "unplanned_outage": "unplanned outage indicator",
        "rebap_preis": "reBAP imbalance price",
        "nrv_saldo_mw": "NRV balance",
        "smard_generation_mw": "SMARD plant generation",
    }
    if column in replacements:
        return replacements[column]
    return column.replace("_", " ")


def role_for_column(column: str) -> str:
    """Return a compact role label for the Markdown table."""

    if column.startswith("new_unplanned_outage_start_next_") or column.startswith(
        "unplanned_outage_active_next_"
    ):
        return "Target"
    if column == "resource_group_id":
        return "Non-feature split metadata"
    if column in {"resource_eic", "timestamp"}:
        return "Key"
    if column in STATIC_COLUMNS:
        return "Static context"
    if column in TIME_FEATURES or column.endswith(("_sin", "_cos")):
        return "Calendar encoding"

    operation = _operation(column)
    if operation is None:
        return "Current/base"

    operation_name, _base, details = operation
    if operation_name == "lag":
        return f"Lag {details}"
    if operation_name == "lead":
        return f"Lead {details}"
    if operation_name == "previous_window":
        _aggregation, window = details.split(":", 1)
        return f"Previous window {window}"
    if operation_name == "future_window":
        _aggregation, window = details.split(":", 1)
        return f"Future window {window}"
    if operation_name == "trailing_window":
        _aggregation, window = details.split(":", 1)
        return f"Trailing window {window}"
    if operation_name in {"previous_delta", "future_delta", "delta"}:
        return f"Change {details}"
    if operation_name == "changed":
        return f"Change flag {details}"
    return "Derived feature"


def description_for_column(column: str, category: str) -> str:
    """Return a short human-readable description."""

    if column in SPECIFIC_DESCRIPTIONS:
        return SPECIFIC_DESCRIPTIONS[column]

    if column.startswith("forecast_daily_"):
        return (
            "Open-Meteo daily forecast/synthesis summary for the row's local date "
            "under the theoretical retrospective weather-backcast convention; "
            "issue time is intentionally ignored."
        )

    start_match = re.fullmatch(r"new_unplanned_outage_start_next_(.+)", column)
    if start_match:
        horizon = _format_horizon_bucket(start_match.group(1))
        return f"Positive when a new unplanned outage starts in the next {horizon} horizon."

    active_match = re.fullmatch(r"unplanned_outage_active_next_(.+)", column)
    if active_match:
        horizon = _format_horizon_bucket(active_match.group(1))
        return f"Positive when an unplanned outage is active in the next {horizon} horizon."

    operation = _operation(column)
    if operation is not None:
        operation_name, base, details = operation
        base_label = _humanize_base(base)
        if operation_name == "lag":
            return f"{base_label.capitalize()} lagged by {_format_window(details)}."
        if operation_name == "lead":
            if column.startswith("forecast_hourly_"):
                return (
                    f"{base_label.capitalize()} at valid time t + "
                    f"{_format_window(details)} under the theoretical retrospective "
                    "weather-backcast convention; issue time is intentionally ignored."
                )
            return f"{base_label.capitalize()} shifted {_format_window(details)} ahead; analytics-only."
        if operation_name in {"previous_window", "future_window", "trailing_window"}:
            aggregation, raw_window = details.split(":", 1)
            aggregation_label = AGGREGATION_LABELS[aggregation]
            window = _format_window(raw_window)
            if operation_name == "previous_window":
                return (
                    f"{aggregation_label} of {base_label} over the previous {window}."
                )
            if operation_name == "future_window":
                return f"{aggregation_label} of {base_label} over the next {window}; analytics-only."
            return f"{aggregation_label} of {base_label} over the trailing {window}."
        if operation_name == "previous_delta":
            return (
                f"Change in {base_label} over the previous {_format_window(details)}."
            )
        if operation_name == "future_delta":
            return f"Change in {base_label} over the next {_format_window(details)}; analytics-only."
        if operation_name == "delta":
            return f"Change in {base_label} over {_format_window(details)}."
        if operation_name == "changed":
            return (
                f"Indicator that {base_label} changed over {_format_window(details)}."
            )

    if category == "Weather":
        return "Current weather feature matched to the plant and timestamp."
    if category == "Hydrology":
        return "Water-level feature for the assigned gauge station."
    if category == "Availability and outage state":
        return "Current or past-only outage-state and history feature."
    if category == "System, load, and price context":
        return "Power-system, load, renewable forecast, price, or balancing context feature."
    if category == "SMARD plant generation":
        return "Plant-level generation feature from the matched SMARD series."
    if category == "Calendar":
        return "Calendar or cyclic time feature for the hourly timestamp."
    if category == "Plant and gauge metadata":
        return "Static plant or gauge metadata used as contextual feature."
    return "Model-view column selected from the shared feature materialization."


def build_columns(columns: list[str]) -> list[ColumnInfo]:
    """Create documented column metadata in source order."""

    seen: set[str] = set()
    documented: list[ColumnInfo] = []
    for index, column in enumerate(columns, start=1):
        if column in seen:
            raise ValueError(f"Duplicate output column detected: {column}")
        seen.add(column)

        category = classify_column(column)
        documented.append(
            ColumnInfo(
                index=index,
                name=column,
                category=category,
                role=role_for_column(column),
                description=description_for_column(column, category),
            )
        )
    return documented


def collect_view_documents() -> list[ViewDocument]:
    """Extract and document the configured model-view columns."""

    documents: list[ViewDocument] = []
    for spec in VIEW_SPECS:
        raw_columns = extract_view_columns(spec.sql_file, spec.view_name)
        documents.append(ViewDocument(spec=spec, columns=build_columns(raw_columns)))
    return documents


def _display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(WORKSPACE_ROOT).as_posix()
    except ValueError:
        return resolved.as_posix()


def _markdown_escape(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def _latex_escape_text(value: str) -> str:
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(char, char) for char in value)


def _latex_url(value: str) -> str:
    return rf"\nolinkurl{{{value}}}"


def _append_category_table(
    lines: list[str], category_columns: list[ColumnInfo]
) -> None:
    lines.append("| # | Column | Role | Description |")
    lines.append("|---:|---|---|---|")
    for column in category_columns:
        lines.append(
            "| "
            f"{column.index} | "
            f"`{column.name}` | "
            f"{_markdown_escape(column.role)} | "
            f"{_markdown_escape(column.description)} |"
        )
    lines.append("")


def feature_profile_counts(columns: list[ColumnInfo]) -> dict[str, int]:
    """Return candidate-feature and information-boundary counts."""

    candidate_features = [
        column
        for column in columns
        if column.category != "Targets" and column.name not in NON_FEATURE_COLUMNS
    ]
    observed_full_day_weather_features = [
        column
        for column in candidate_features
        if column.name in OBSERVED_FULL_DAY_WEATHER_COLUMNS
    ]
    forecast_lead_features = []
    observed_future_features = []
    for column in candidate_features:
        operation = _operation(column.name)
        if operation is None:
            continue
        if operation[0] == "lead" and column.name.startswith("forecast_hourly_"):
            forecast_lead_features.append(column)
        elif operation[0] in {
            "lead",
            "future_window",
            "future_delta",
        }:
            observed_future_features.append(column)

    return {
        "candidate_features": len(candidate_features),
        "forecast_lead_features": len(forecast_lead_features),
        "observed_full_day_weather_features": len(observed_full_day_weather_features),
        "forward_looking_features": len(observed_future_features),
        "later_realised_features": (
            len(observed_full_day_weather_features) + len(observed_future_features)
        ),
        "smard_features": sum(
            column.name.startswith("smard_generation_") for column in candidate_features
        ),
        "non_feature_metadata": sum(
            column.name in NON_FEATURE_COLUMNS - {"timestamp"} for column in columns
        ),
    }


def feature_profile_summary(counts: dict[str, int]) -> str:
    """Summarise the predictor and information-boundary counts."""

    candidate_count = counts["candidate_features"]
    forecast_lead_count = counts["forecast_lead_features"]
    full_day_count = counts["observed_full_day_weather_features"]
    forward_count = counts["forward_looking_features"]
    later_realised_count = counts["later_realised_features"]
    smard_count = counts["smard_features"]
    if later_realised_count == 0:
        if forecast_lead_count:
            summary = (
                f"The view exposes {candidate_count} candidate predictors, including "
                f"{forecast_lead_count} forecast-weather valid-time lead variables, "
                "and contains no observed full-day weather aggregates or observed "
                "lead, next-window, or future-delta markers."
            )
        else:
            summary = (
                f"The view exposes {candidate_count} candidate predictors and contains "
                "no forecast leads, observed full-day weather aggregates, or observed "
                "lead, next-window, or future-delta markers."
            )
    else:
        summary = (
            f"The view exposes {candidate_count} candidate predictors, including "
            f"{forecast_lead_count} forecast-weather valid-time leads. Its "
            f"deliberately leakage-permitting block contains {later_realised_count} "
            f"later-realised predictors: {full_day_count} observed full-day weather "
            f"aggregates plus {forward_count} observed lead, next-window, or "
            "future-delta markers; this block is non-operational and is retained "
            "only by known-futures."
        )
    if smard_count:
        summary += (
            f" The predictor count includes {smard_count} SMARD generation variables; "
            "resource_group_id is split metadata and is not a predictor."
        )
    return summary


def build_view_section(spec: ViewSpec, columns: list[ColumnInfo]) -> list[str]:
    """Build the Markdown section for one final model view."""

    counts = feature_profile_counts(columns)
    lines = [
        f"## `{spec.view_name}`",
        "",
        spec.purpose,
        "",
        f"Column definition: `{spec.view_name}` in `{_display_path(spec.sql_file)}`.",
        f"Column count: {len(columns)}.",
        "",
        feature_profile_summary(counts),
        "",
        "### Category counts",
        "",
        "| Category | Columns |",
        "|---|---:|",
    ]

    for category in CATEGORY_ORDER:
        count = sum(1 for column in columns if column.category == category)
        if count:
            lines.append(f"| {category} | {count} |")
    lines.append("")

    for category in CATEGORY_ORDER:
        category_columns = [column for column in columns if column.category == category]
        if not category_columns:
            continue
        lines.append(f"### {category}")
        lines.append("")
        _append_category_table(lines, category_columns)

    return lines


def build_markdown(documents: list[ViewDocument]) -> str:
    """Build the complete Markdown document."""

    lines = [
        "# Model View Column Overview",
        "",
        "Generated with `python -m docs.scripts.generate_model_view_columns`.",
        "The generator reads the versioned SQL view definitions and documents the",
        "column definitions of the four final model-entry views used by the thesis.",
        "",
        "The technical identifier `known_at_t` denotes a release-time-unverified",
        "retrospective valid-time grid. It is not a claim that every source",
        "value was historically available at timestamp t: source-specific publication",
        "delays and revisions and historical forecast issue or run times are not",
        "replayed.",
        "",
        "`known_futures` is a deliberately leakage-permitting, non-operational",
        "retrospective sensitivity set. On the same eligibility and targets, it adds",
        "287 later-realised predictors to `known_at_t`: 11 observed full-day weather",
        "aggregates plus 276 observed lead, next-window, or future-delta markers.",
        "`known_at_t` retains forecast-weather valid-time leads through 168 hours but",
        "excludes that later-realised block. Each source-order list is extracted from",
        "its corresponding versioned entry view.",
        "",
        "Each information set also has a SMARD-enhanced sibling. It adds 10",
        "plant-generation predictors on the complete-SMARD cohort and carries",
        "`resource_group_id` only as non-feature split metadata.",
        "",
        "Role labels use `lag` for past values, `lead` for forecast or retrospective",
        "future values, `future window` for observed retrospective information, and",
        "`target` for supervised labels.",
        "",
        "The LaTeX appendix generated by the same script is intentionally compact;",
        "this Markdown file keeps the full source-order inventory.",
        "",
    ]

    for document in documents:
        lines.extend(build_view_section(document.spec, document.columns))

    return "\n".join(lines).rstrip() + "\n"


def _view_section_title(spec: ViewSpec) -> str:
    if spec.view_name.endswith("_smard"):
        return f"{spec.view_name} columns"
    return f"{spec.view_name} model-view columns"


def _view_section_label(spec: ViewSpec) -> str:
    view_slug = spec.view_name.replace(".", "-").replace("_", "-")
    return f"sec:appendix-{view_slug}-columns"


def _append_latex_category_count_table(
    lines: list[str], columns: list[ColumnInfo]
) -> None:
    lines.extend(
        [
            r"{\small",
            r"\setlength{\tabcolsep}{4pt}",
            r"\begin{longtable}{@{}L{0.31\linewidth}rL{0.48\linewidth}@{}}",
            r"\hline",
            r"Feature group & Columns & Scope \\",
            r"\hline",
            r"\endfirsthead",
            r"\multicolumn{3}{l}{Feature groups -- continued}\\",
            r"\hline",
            r"Feature group & Columns & Scope \\",
            r"\hline",
            r"\endhead",
            r"\hline",
            r"\endfoot",
        ]
    )
    for category in CATEGORY_ORDER:
        count = sum(1 for column in columns if column.category == category)
        if count:
            summary = CATEGORY_SUMMARIES[category]
            lines.append(
                f"{_latex_escape_text(category)} & "
                f"{count} & "
                f"{_latex_escape_text(summary)} \\\\"
            )
    lines.extend([r"\end{longtable}", r"}", ""])


def role_family_for_column(column: ColumnInfo) -> str:
    """Return a high-level role family for compact LaTeX summaries."""

    if column.category == "Targets":
        return "Supervised labels"
    if column.name == "resource_group_id":
        return "Non-feature metadata"
    if column.name in {"resource_eic", "timestamp"}:
        return "Row keys"
    if column.name in STATIC_COLUMNS:
        return "Static context"
    if (
        column.name in TIME_FEATURES
        or column.name == "is_holiday"
        or column.name.endswith(("_sin", "_cos"))
    ):
        return "Calendar encodings"

    operation = _operation(column.name)
    if operation is None:
        return "Current/base predictors"

    operation_name, _base, _details = operation
    if operation_name == "lag":
        return "Lagged predictors"
    if operation_name == "lead":
        return "Lead variables"
    if operation_name == "trailing_window":
        return "Trailing-window aggregates"
    if operation_name == "previous_window":
        return "Previous-window aggregates"
    if operation_name == "future_window":
        return "Future-window aggregates"
    if operation_name in {"previous_delta", "future_delta", "delta"}:
        return "Change features"
    if operation_name == "changed":
        return "Change flags"
    return "Current/base predictors"


def _append_latex_role_family_table(
    lines: list[str], columns: list[ColumnInfo]
) -> None:
    role_counts = {
        role_family: sum(
            1 for column in columns if role_family_for_column(column) == role_family
        )
        for role_family in ROLE_FAMILY_ORDER
    }

    lines.extend(
        [
            r"{\small",
            r"\setlength{\tabcolsep}{4pt}",
            r"\begin{longtable}{@{}L{0.31\linewidth}rL{0.48\linewidth}@{}}",
            r"\hline",
            r"Role family & Columns & Meaning \\",
            r"\hline",
            r"\endfirsthead",
            r"\multicolumn{3}{l}{Role families -- continued}\\",
            r"\hline",
            r"Role family & Columns & Meaning \\",
            r"\hline",
            r"\endhead",
            r"\hline",
            r"\endfoot",
        ]
    )
    for role_family in ROLE_FAMILY_ORDER:
        count = role_counts[role_family]
        if not count:
            continue
        summary = ROLE_FAMILY_SUMMARIES[role_family]
        lines.append(
            f"{_latex_escape_text(role_family)} & "
            f"{count} & "
            f"{_latex_escape_text(summary)} \\\\"
        )
    lines.extend([r"\end{longtable}", r"}", ""])


def _latex_catalogue_scope(counts: dict[str, int]) -> str:
    later_realised_count = counts["later_realised_features"]
    if later_realised_count:
        scope = (
            "Deliberately leakage-permitting and non-operational; "
            f"{later_realised_count} later-realised predictors comprise "
            f"{counts['observed_full_day_weather_features']} observed full-day "
            "weather aggregates plus "
            f"{counts['forward_looking_features']} observed lead, next-window, "
            "or future-delta markers."
        )
    else:
        scope = (
            "Release-time-unverified retrospective valid-time profile; "
            f"{counts['forecast_lead_features']} forecast-weather valid-time "
            "leads and no later-realised observed block."
        )

    if counts["smard_features"]:
        scope += (
            f" Includes {counts['smard_features']} SMARD predictors; "
            "resource_group_id remains non-feature split metadata."
        )
    return scope


def _append_latex_view_catalogue(
    lines: list[str], documents: list[ViewDocument]
) -> None:
    lines.extend(
        [
            r"\section{Compact four-view catalogue}",
            r"\label{sec:appendix-model-view-catalogue}",
            r"",
            r"{\small",
            r"\setlength{\tabcolsep}{4pt}",
            r"\begin{longtable}{@{}L{0.22\linewidth}rrL{0.48\linewidth}@{}}",
            r"\hline",
            r"View & Columns & Predictors & Information boundary and profile \\",
            r"\hline",
            r"\endfirsthead",
            r"\multicolumn{4}{l}{Model-view catalogue -- continued}\\",
            r"\hline",
            r"View & Columns & Predictors & Information boundary and profile \\",
            r"\hline",
            r"\endhead",
            r"\hline",
            r"\endfoot",
        ]
    )
    for document in documents:
        counts = feature_profile_counts(document.columns)
        lines.append(
            f"{_latex_url(document.spec.view_name)} & "
            f"{len(document.columns)} & "
            f"{counts['candidate_features']} & "
            f"{_latex_escape_text(_latex_catalogue_scope(counts))} \\\\"
        )
    lines.extend([r"\end{longtable}", r"}", ""])


def build_latex(documents: list[ViewDocument]) -> str:
    """Build the generated LaTeX appendix section."""

    documents_by_name: dict[str, ViewDocument] = {}
    for document in documents:
        view_name = document.spec.view_name
        if view_name in documents_by_name:
            raise ValueError(f"Duplicate model-view document: {view_name}")
        documents_by_name[view_name] = document

    missing_view_names = [
        view_name
        for view_name in THESIS_LATEX_VIEW_NAMES
        if view_name not in documents_by_name
    ]
    if missing_view_names:
        missing = ", ".join(missing_view_names)
        raise ValueError(f"Missing Thesis model-view document(s): {missing}")

    thesis_documents = [
        documents_by_name[view_name] for view_name in THESIS_LATEX_VIEW_NAMES
    ]

    lines = [
        r"% !TeX root = ../main.tex",
        r"% Generated with power-plant-unavailability/docs/scripts/generate_model_view_columns.py.",
        r"",
        r"\chapter{Model view column overview}",
        r"\label{ch:appendix-model-view-columns}",
        r"",
        "This appendix chapter is generated from the versioned SQL view definitions.",
        "It covers all four final model-entry views. The technical identifier",
        rf"{_latex_url('ml.known_at_t')} denotes a release-time-unverified",
        "retrospective valid-time grid, not a claim that every source value",
        "was historically available at timestamp t. Source-specific publication",
        "delays and revisions and historical forecast issue or run times are not",
        "replayed. The corresponding known-futures views are deliberately",
        "leakage-permitting and non-operational. On the same eligibility and targets,",
        "they add 287 later-realised predictors: 11 observed full-day weather",
        "aggregates plus 276 observed lead, next-window, or future-delta markers.",
        "Each information set has a SMARD-enhanced sibling with 10 additional",
        "plant-generation predictors and a split-group identifier carried only as",
        "non-feature metadata. To avoid reproducing several hundred generated rows",
        "in print, the four profiles below summarise feature groups and transformation",
        "families. The full technical source-order inventory with column names, roles",
        "and short descriptions is kept in the generated Markdown file",
        rf"{_latex_url('Thesis/appendix/model_view_columns.md')}.",
        r"",
    ]

    _append_latex_view_catalogue(lines, thesis_documents)

    for document in thesis_documents:
        spec = document.spec
        columns = document.columns
        counts = feature_profile_counts(columns)
        lines.extend(
            [
                rf"\section{{{_latex_escape_text(_view_section_title(spec))}}}",
                rf"\label{{{_view_section_label(spec)}}}",
                r"",
                _latex_escape_text(spec.purpose),
                r"",
                "Model view and column definition: "
                rf"{_latex_url(spec.view_name)} in "
                rf"{_latex_url(_display_path(spec.sql_file))}.",
                rf"Column count: {len(columns)}.",
                _latex_escape_text(feature_profile_summary(counts)),
                r"",
                r"\subsection{Feature-group profile}",
                r"",
            ]
        )
        _append_latex_category_count_table(lines, columns)

        lines.extend([r"\subsection{Transformation profile}", ""])
        _append_latex_role_family_table(lines, columns)

    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    """Generate the appendix Markdown and LaTeX files."""

    args = parse_args()
    documents = collect_view_documents()
    markdown = build_markdown(documents)
    latex = build_latex(documents)

    output_path = args.output.resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(markdown, encoding="utf-8", newline="\n")

    tex_output_path = args.tex_output.resolve()
    tex_output_path.parent.mkdir(parents=True, exist_ok=True)
    tex_output_path.write_text(latex, encoding="utf-8", newline="\n")

    if args.print_to_stdout:
        print(markdown)
    else:
        print(f"Wrote {_display_path(output_path)}")
        print(f"Wrote {_display_path(tex_output_path)}")


if __name__ == "__main__":
    main()
