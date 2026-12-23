# this_file: src/fontlabapp/studios/vertical_metrics/calculate.py
# SPDX-License-Identifier: Apache-2.0
"""Calculate tab: Calculate Vertical Metrics (Font Info) and Vertical Metrics Reporter (Reports).

Opening Calculate or pressing Refresh measures the bounds of every nonempty
glyph in every master (``scan_bounds``, the original 2.5 s interactive deadline) and the
dry run lists, per master in scope, the font-info fields that would enclose
every glyph, rounded outward (``enclosing_metrics``): padding 0–2000 and line
gap 0–32767 (both default 0); the hhea and Win groups are ticked, the OS/2
Typo group (= FontLab's own ascender, descender and line gap) is optional
and off, as in the original. "Apply Changes" writes exactly the listed plan
through the original writer ``core.scripting.write_font_info`` (it refuses a
value that changed since the preview) as one
``Vertical Metrics: calculate metrics of <masters>`` Undo step. Bounds are
captured on Refresh and checked again before Apply.

Only names are needed for bounds. Reading flGlyph.fgGlyph can erase the
glyph note, so the scan reads names directly in legacy font order.

Reporter: "Compare open fonts" reads eight stored metrics of every master in
every open font (``metrics.vertical.native.capture``) and shows the original
text report (``metrics.vertical.model.render``). It only reads.
"""

import math
import time
from typing import Any

from PythonQt import QtGui

from fontlabapp.core.scripting import current_package, write_font_info

from fontlabapp.qt.help import set_help

from .._kerning import ERRORS, Tool
from .._kerning_ui import bar_button, check, combo, get, label, row, spin
from .. import _records
from . import _shared
from ._shared import MasterTable, ap

GROUP_HELP = (
    "Sets the OS/2 Typo values. These also set FontLab’s ascender, descender and line gap.",
    "Sets the hhea ascender, descender and line gap. The descender is zero or negative.",
    "Sets Win ascent and descent to enclose the outlines. Win descent is a positive distance below the baseline.",
)


def check_deadline(deadline: float) -> None:
    if time.monotonic() > deadline:
        raise ValueError("Font too large for an interactive scan; no changes made.")


def glyph_records(package: Any, deadline: float = math.inf) -> list[tuple[str, list[int]]]:
    """Keep the original encoding API for callers that need secondary codes."""
    check_deadline(deadline)
    check = None if deadline == math.inf else lambda: check_deadline(deadline)
    records = _records.glyph_records(package, check=check)
    check_deadline(deadline)
    return records


def _glyph_names(package: Any, deadline: float) -> list[str]:
    active = current_package()
    if active is None or active.id != package.id:
        raise ValueError("Activate the original font and reopen this tool.")
    legacy = ap.FL.fl.font
    names = []
    for i in range(len(legacy)):
        check_deadline(deadline)
        names.append(legacy[i].name)
    return names


METRIC_FIELDS = [
    "openTypeOS2TypoAscender",
    "openTypeOS2TypoDescender",
    "openTypeOS2TypoLineGap",
    "openTypeHheaAscender",
    "openTypeHheaDescender",
    "openTypeHheaLineGap",
    "openTypeOS2WinAscent",
    "openTypeOS2WinDescent",
]
GROUPS = [  # (label, fields): FontLab's ascender/descender/line gap are the typo fields
    ("OS/2 Typo", METRIC_FIELDS[0:3]),
    ("hhea", METRIC_FIELDS[3:6]),
    ("Win", METRIC_FIELDS[6:8]),
]
LABELS = {
    "openTypeOS2TypoAscender": "Typo ascender",
    "openTypeOS2TypoDescender": "Typo descender",
    "openTypeOS2TypoLineGap": "Typo line gap",
    "openTypeHheaAscender": "hhea ascender",
    "openTypeHheaDescender": "hhea descender",
    "openTypeHheaLineGap": "hhea line gap",
    "openTypeOS2WinAscent": "Win ascent",
    "openTypeOS2WinDescent": "Win descent",
}


def number(value: Any) -> Any:
    """965.0 -> 965 for display."""
    return int(value) if isinstance(value, float) and value.is_integer() else value


def enclosing_metrics(low: float, high: float, padding: int, gap: int) -> list[float]:
    """Round bounds outward and validate OpenType metric limits."""
    if (
        not all(math.isfinite(v) for v in (low, high, padding, gap))
        or low > high
        or not 0 <= padding <= 2000
        or not 0 <= gap <= 32767
    ):
        raise ValueError("Use finite bounds, padding 0–2000 and line gap 0–32767.")
    ascent = max(0, math.ceil(high) + padding)
    descent = min(0, math.floor(low) - padding)
    if ascent > 32767 or descent < -32768:
        msg = "Bounds exceed signed 16-bit typo/hhea limits."
        raise ValueError(msg)
    return [ascent, descent, gap, ascent, descent, gap, ascent, -descent]


def scan_bounds(package: Any) -> dict[str, tuple[float, float, int]]:
    """Measure all nonempty glyph bounds with an interactive deadline."""
    deadline = time.monotonic() + 2.5
    names = _glyph_names(package, deadline)
    result = {}
    for master in package.masters:
        lows, highs = [], []
        for name in names:
            check_deadline(deadline)
            layer = package.findName(name).findLayer(master)
            if layer is None or layer.isNull:
                continue
            box = layer.boundingBox
            if box.width() == 0 and box.height() == 0:
                continue
            lows.append(box.y())
            highs.append(box.y() + box.height())
        if lows:
            result[master] = (min(lows), max(highs), len(lows))
    return result


def metric_plan(
    package: Any,
    bounds: Any,
    masters: Any,
    padding: Any,
    gap: Any,
    fields: Any = METRIC_FIELDS,
) -> Any:
    """Build selected master and metric edits while restoring the active master."""
    original = package.master
    changes = []
    try:
        for master in masters:
            if master not in bounds:
                continue
            package.setMaster(master)
            values = enclosing_metrics(*bounds[master][:2], padding, gap)
            changes.extend(
                (master, k, getattr(package.info, k), v)
                for k, v in zip(METRIC_FIELDS, values, strict=False)
                if k in fields
            )
    finally:
        package.setMaster(original)
    return changes


class CalculatePanel(_shared.EditPanel):
    """Calculate Vertical Metrics, with the Vertical Metrics Reporter below."""

    def __init__(self, tool: Tool) -> None:
        super().__init__(tool)
        settings = QtGui.QHBoxLayout()
        self.layout.addLayout(settings)
        self.scope = combo(
            self.widget,
            ["Current master", "All masters"],
            _shared.keep(self, self.show_plan),
        )
        row(
            self.widget,
            self.page.inputs,
            "Scope",
            self.scope,
            "Fit the current master or each master separately to its own glyphs. Empty masters are skipped.",
        )
        self.padding = spin(
            self.widget, 0, 2000, 0, slot=_shared.keep(self, self.show_plan)
        )
        row(
            self.widget,
            settings,
            "Padding",
            self.padding,
            "Adds this many font units above and below the outermost glyph bounds, rounded outwards.",
        )
        self.gap = spin(
            self.widget, 0, 32767, 0, slot=_shared.keep(self, self.show_plan)
        )
        row(
            self.widget,
            settings,
            "Line gap",
            self.gap,
            "Extra space between lines in font units. This affects Typo and hhea only.",
        )
        self.page.inputs.addStretch(1)
        settings.addStretch(1)
        groups = QtGui.QHBoxLayout()
        self.layout.addLayout(groups)
        self.group_checks = [check(self.widget, groups, text, index > 0, _shared.keep(self, self.show_plan), GROUP_HELP[index])
                             for index, (text, _) in enumerate(GROUPS)]  # fmt: skip
        groups.addStretch(1)
        self.grid = MasterTable(
            self.widget, self.layout, ["Master · field", "Current", "Proposed"]
        )

        self.layout.setStretchFactor(self.grid.view, 2)
        self.grid.view.horizontalHeader().setSectionResizeMode(
            0, QtGui.QHeaderView.ResizeToContents
        )
        set_help(
            self.grid.view,
            "Calculated metrics",
            "Compares the current and proposed values in font units. Apply sets the ticked "
            "groups for the chosen masters in one Undo step.",
        )
        compare_button = bar_button(
            self.widget,
            "Compare open fonts",
            _shared.keep(self, self.compare),
            "Compares eight stored metrics across all masters of every open font. "
            "Run again to update the report after edits.",
        )
        self.extra_buttons = (compare_button,)
        self.actions(
            "Discards the calculated values. Refresh to measure the glyphs again.",
            self.show_plan,
        )
        self.report_status = label(self.widget, self.layout)
        self.report = QtGui.QPlainTextEdit(self.widget)
        self.report.setReadOnly(True)
        self.report.setAccessibleName("Vertical metrics report")
        self.report.setPlaceholderText(
            "Choose Compare open fonts to list differences between masters."
        )
        set_help(
            self.report,
            "Vertical metrics report",
            "Lists values in font units where masters differ. None means a value is unset. "
            "Select text to copy it.",
        )
        self.layout.addWidget(self.report, 1)
        self.bounds: dict[str, tuple[float, float, int]] = {}
        self.plan: list[tuple] = []
        self.baseline = self.settings()
        self.deferred = True
        tool.shell.connect(tool.shell.tabs.currentChanged, self.tab_changed)

    def reload_view(self) -> None:
        self.deferred = get(self.tool.shell.tabs.currentWidget) is not self.widget
        if self.deferred:
            self.clear()
        else:
            super().reload_view()

    def tab_changed(self, index: int) -> None:
        if self.tool.shell.tabs.widget(index) is self.widget:
            if self.deferred:
                self.reload_view()
            else:
                self.compare()

    def revert(self) -> None:
        self.clear()
        self.status.setText("Refresh to measure the glyphs again.")

    def clear(self) -> None:
        self.bounds, self.plan = {}, []
        self.baseline = self.settings()
        self.show_rows()

    def dirty(self) -> bool:
        """The plan of an opened tab is only a proposal; it is a draft once a control differs from the last refresh."""
        return self.can_apply and self.settings() != self.baseline

    def settings(self) -> tuple:
        controls = (self.scope.currentIndex, self.padding.value, self.gap.value)
        return (
            *(get(value) for value in controls),
            *(box.isChecked() for box in self.group_checks),
        )

    def refresh(self) -> None:
        self.subtitle.setText(
            "Fit the metrics to all nonempty glyphs. Refresh after editing outlines."
        )
        self.clear()
        self.compare()
        if self.tool.package is not None:
            package = self.tool.shell.package()
            self.current = package.master
            self.master_names = list(package.masters)
            self.scope.setItemText(0, f"Current master ({self.current})")
            self.scope.setItemText(1, f"All masters ({len(self.master_names)})")
            self.bounds = scan_bounds(package)
        self.show_plan()

    def fields(self) -> list[str]:
        return [
            f
            for box, (_, group) in zip(self.group_checks, GROUPS, strict=True)
            if box.isChecked()
            for f in group
        ]

    def masters(self) -> list[str]:
        return self.master_names if get(self.scope.currentIndex) else [self.current]

    def show_plan(self) -> None:
        """Build the explicit per-master plan from the controls (the original ``changes``)."""
        self.plan = []
        try:
            if self.tool.package is not None and self.bounds:
                self.plan = metric_plan(
                    self.tool.package, self.bounds, self.masters(),
                    get(self.padding.value), get(self.gap.value), self.fields(),
                )
        finally:
            self.show_rows()

    def show_rows(self) -> None:
        self.grid.set_rows(
            [
                (m + " · " + LABELS[k], number(old), number(new))
                for m, k, old, new in self.plan
            ]
        )
        changed = [c for c in self.plan if c[2] != c[3]]
        self.can_apply = bool(changed)
        if self.tool.package is None:
            self.status.setText("Open a font first.")
        else:
            self.status.setText(
                f"{_shared.plural(len(changed), 'metric field')} to change"
            )

    def apply(self) -> None:
        plan = list(self.plan)
        if self.tool.package is None or not any(old != new for _, _, old, new in plan):
            raise ValueError("Nothing to change.")
        package = self.tool.package
        try:
            if (
                package.master != self.current
                or list(package.masters) != self.master_names
            ):
                raise ValueError(
                    "Master changed. Please refresh before applying metrics."
                )
            if scan_bounds(package) != self.bounds:
                raise ValueError(
                    "Glyph bounds changed. Please refresh before applying metrics."
                )
        except ERRORS:
            self.clear()
            raise
        title = _shared.label("calculate metrics", [c[0] for c in plan if c[2] != c[3]])
        result = write_font_info(self.tool.package, plan, undo_name=title)
        refresh_error = ""
        try:
            self.tool.reload()
        except ERRORS as error:
            refresh_error = f" · Refresh failed: {error}"
        note = f" · {result['pending_note']}" if result.get("pending_note") else ""
        self.tool.say(
            f"Applied {_shared.plural(result['changed'], 'metric field')}{note}{refresh_error}"
        )

    def compare(self) -> None:
        """The Vertical Metrics Reporter: one read of every open font and master."""
        self.report.setPlainText("")
        try:
            reporter = _shared.backends().reporter
            report = reporter.native.capture()
            self.report.setPlainText(reporter.model.render(report))
        except ERRORS as error:
            self.report_status.setText(str(error))
            return
        self.report_status.setText(f"{report.fonts} fonts, {len(report.rows)} masters")


__all__ = ["GROUPS", "LABELS", "METRIC_FIELDS", "CalculatePanel", "enclosing_metrics", "glyph_records",
           "metric_plan", "number", "scan_bounds"]  # fmt: skip
