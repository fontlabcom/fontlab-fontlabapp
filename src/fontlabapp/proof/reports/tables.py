# this_file: src/fontlabapp/proof/reports/tables.py
# SPDX-License-Identifier: Apache-2.0
"""Turn a report (plain JSON values) into sections with columns and rows.

Used by ``proof.reports.ui``. No Qt and no font access: the values are detached.
"""

import json
from dataclasses import dataclass
from typing import Any

#: Columns whose values name one glyph, in this order of preference.
GLYPH_KEYS = ("glyph", "glyph_name", "glyph_pair")
_SMALL_CAPS = {
    "excluded_nonexporting": "Excluded from export",
    "unclassified": "Unknown case",
    "unknown_mapping": "Unknown character",
    "missing_lowercase_smallcaps": "No small cap for lowercase",
    "missing_uppercase_smallcaps": "No small cap for capital",
    "orphan_smallcaps": "No capital or lowercase partner",
    "missing_smallcap_capitals": "No capital partner",
    "missing_smallcap_lowercase": "No lowercase partner",
    "legacy_capitals_without_smallcaps": "No lowercase .sc partner",
    "legacy_lowercase_without_smallcaps": "No .sc partner",
}
_CASE_PAIRS = {
    "excluded_ligature": "skipped ligature",
    "excluded_math": "skipped math symbol",
    "unknown_mapping": "unknown character",
}


@dataclass(frozen=True)
class Section:
    """One table. ``glyphs`` holds the glyph names of each row, or is empty."""

    title: str
    columns: tuple[str, ...]
    rows: tuple[tuple[Any, ...], ...]
    glyphs: tuple[tuple[str, ...], ...] = ()
    note: str = ""


def small_caps(report: dict) -> list[Section]:
    """Keep the original group order and list each affected glyph by name."""
    rows = [
        (name, label)
        for key, label in _SMALL_CAPS.items()
        for name in report.get(key, ())
    ]
    for key, issue in (
        ("kerning_mismatches", "Different"),
        ("unknown_groups", "Unclear"),
    ):
        rows += [
            (
                row["glyph"],
                f"{issue} {row['side']} kerning class compared with {row['capital']}",
            )
            for row in report.get(key, ())
        ]
    note = "" if rows else "No small-cap issues found."
    names = tuple((row[0],) for row in rows)
    return [Section("Small caps", ("Glyph", "Issue"), tuple(rows), names, note)]


def case_pairs(report: dict) -> list[Section]:
    """One section for each font: its glyphs and their case partners."""
    sections = []
    for font in report["fonts"]:
        rows = [(row["glyph"], _case_result(row)) for row in font["report"]["rows"]]
        title = f"{font['label']} — {font['master']}"
        # Only the current font is behind the preview.
        shown = font.get("identity") == report.get("current_id")
        names = tuple((row[0],) for row in rows) if shown else ()
        sections.append(Section(title, ("Glyph", "Result"), tuple(rows), names))
    return sections or [
        Section("Fonts", ("Glyph", "Result"), (), note="No fonts to compare.")
    ]


def _case_result(row: dict) -> str:
    status = row["status"]
    if status == "missing":
        result = f"missing {row['direction']}"
    elif status == "export_mismatch":
        result = f"{row['counterpart']} is excluded from export"
    elif status == "matched":
        result = f"matched {row['counterpart']}"
    else:
        result = _CASE_PAIRS.get(status, status)
    return result + ("  ·  unknown category" if row.get("metadata_unknown") else "")


def heading(key: Any) -> str:
    """``glyph_count`` as a person writes it: ``Glyph count``."""
    text = str(key).replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def _cell(value: Any) -> Any:
    if value is None:
        return "–"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float, str)):
        return value
    if isinstance(value, list) and not any(isinstance(v, (dict, list)) for v in value):
        return ", ".join(str(_cell(item)) for item in value)
    return json.dumps(value, ensure_ascii=False)


def _table(title: str, items: Any) -> Section:
    """A list, or a mapping with its keys in a first column, as one table."""
    named = isinstance(items, dict)
    values = list(items.values()) if named else list(items)
    first = [("Name",)] if named else []
    if all(isinstance(value, dict) for value in values):
        keys = list(dict.fromkeys(key for value in values for key in value))
        columns = [heading(key) for key in keys]
        body = [tuple(_cell(value.get(key, "")) for key in keys) for value in values]
        glyph = next((key for key in GLYPH_KEYS if key in keys), None)
        names = tuple(_names(value.get(glyph)) for value in values) if glyph else ()
    elif all(isinstance(value, list) for value in values) and not named:
        width = max(len(value) for value in values)
        columns = [str(number + 1) for number in range(width)]
        body = [
            tuple(_cell(v) for v in value) + ("",) * (width - len(value))
            for value in values
        ]
        names = ()
    else:
        columns, body, names = ["Value"], [(_cell(value),) for value in values], ()
    if named:
        columns = [first[0][0], *columns]
        body = [(str(key), *row) for key, row in zip(items, body, strict=True)]
    return Section(title, tuple(columns), tuple(body), names)


def _names(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,)
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return tuple(value)
    return ()


def sections(report: Any) -> list[Section]:
    """Simple values first as "Summary", then one table for each list or group."""
    if isinstance(report, list):
        return [_table("Rows", report)] if report else [_empty()]
    if not isinstance(report, dict):
        return [Section("Summary", ("Value",), ((_cell(report),),))]
    tables = {k: v for k, v in report.items() if isinstance(v, (dict, list)) and v}
    summary = tuple(
        (heading(key), "none" if value in ([], {}) else _cell(value))
        for key, value in report.items()
        if key not in tables
    )
    found = [Section("Summary", ("Name", "Value"), summary)] if summary else []
    for key, value in tables.items():
        found += _split(heading(key), value)
    return found or [_empty()]


def _split(title: str, items: Any) -> list[Section]:
    """``items`` as one table; lists of records inside its rows become tables of their own."""
    values = items.values() if isinstance(items, dict) else items
    inner = []
    for value in values:
        if not isinstance(value, dict):
            return [_table(title, items)]
        name = next((v for v in value.values() if isinstance(v, str)), title)
        inner.append(
            [(f"{name} · {heading(k)}", v) for k, v in value.items() if _records(v)]
        )
    if not any(inner):
        return [_table(title, items)]

    def outer(value: dict) -> dict:
        return {k: len(v) if _records(v) else v for k, v in value.items()}

    if isinstance(items, dict):
        short: Any = {key: outer(value) for key, value in items.items()}
    else:
        short = [outer(value) for value in items]
    return [_table(title, short), *(_table(t, v) for group in inner for t, v in group)]


def _records(value: Any) -> bool:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, dict) for item in value)
    )


def _empty() -> Section:
    return Section("Summary", ("Name", "Value"), (), note="The report is empty.")
