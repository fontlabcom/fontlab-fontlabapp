# this_file: src/fontlabapp/studios/advance_widths/chart.py
# SPDX-License-Identifier: Apache-2.0
"""Compare advance widths or ink areas across masters in first-axis order."""

from typing import Any

from PythonQt import QtCore, QtGui

from fontlabapp.core.scripting import (
    masters_api,
    masters_make_table,
    masters_view_types,
)
from fontlabapp.qt.help import set_help

from .._kerning import Tool
from .._kerning_ui import BarText, Panel, button, check, get
from . import widths
from ._layers import check_source

MAX_SERIES = 12
MAX_AREAS = 10


class ChartPanel(Panel):
    """Width Chart and Glyph Weight Chart."""

    BAR_STATUS = True
    primary = "refresh"

    def __init__(self, tool: Tool) -> None:
        super().__init__(tool)
        self.ink = check(
            self.widget,
            self.layout,
            "Show ink area",
            False,
            self.reload_view,
            "Compare glyph weight in square font units. Clear to compare advance widths.",
        )
        views = masters_view_types()
        self.chart = views.LineChart(self.widget)
        self.bars = views.BarChart(self.widget)
        set_help(
            self.bars, "Glyph weight", "Each group shows one glyph across all masters."
        )
        for view in (self.chart, self.bars):
            view.report = self.paint_report
            view.before_draw = lambda: check_source(tool)
            self.layout.addWidget(view, 1)
        self.table = masters_make_table(["Glyph"], 90)
        self.table.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        self.table.horizontalHeader().setSectionResizeMode(
            QtGui.QHeaderView.ResizeToContents
        )
        set_help(
            self.table,
            "Ink area",
            "Shows the area of each glyph in square font units. Missing layers count as zero.",
        )
        self.layout.addWidget(self.table)
        self.status = BarText(self)
        self.footer_twins = [button(self.widget, self.layout, "Refresh", tool.reload)]
        self.data: dict[str, Any] = {}

    def own_text(self) -> str:
        return self.status.text() or self.subtitle.text()

    def clear(self) -> None:
        self.data = {}
        self.chart.masters, self.chart.series = [], []
        self.bars.masters, self.bars.groups = [], []
        self.table.setRowCount(0)
        self.table.setColumnCount(1)
        self.chart.update()
        self.bars.update()
        self.status.setText("")

    def paint_report(self, text: str) -> None:
        if self.data:
            self.clear()
            self.status.setText(text)

    def refresh(self) -> None:
        tool = self.tool
        self.clear()
        ink = get(self.ink.isChecked)
        self.chart.setVisible(not ink)
        self.bars.setVisible(ink)
        self.table.setVisible(ink)
        if tool.package is None:
            self.subtitle.setText("Open a font first.")
            return
        check_source(tool)
        names = tool.selected_names()
        glyphs = widths.find_glyphs(tool.package, names)
        if len(glyphs) != len(names):
            raise ValueError("A selected glyph is missing. Press Refresh.")
        if not glyphs:
            self.subtitle.setText(
                "Select glyphs in the Font window, then press Refresh."
            )
            return
        count = len(glyphs)
        self.subtitle.setText(f"{count} glyph{'s' if count != 1 else ''}")
        order = widths.master_order(tool.package)
        limit = MAX_AREAS if ink else MAX_SERIES
        if ink:
            self.show_areas(glyphs[:limit], order)
            title = "Ink area per master · overlapping contours count twice"
        else:
            for glyph in glyphs[:limit]:
                self.data[glyph.name] = widths.master_widths(glyph, order)
            self.chart.masters = order
            self.chart.series = [
                (name, [w for (_, w) in row]) for name, row in self.data.items()
            ]
            self.chart.update()
            title = f"Advance widths across {len(order)} masters"
        check_source(tool)
        if widths.master_order(tool.package) != order:
            raise ValueError("Master order changed. Press Refresh.")
        note = f" · first {limit} glyphs shown" if count > limit else ""
        self.status.setText(title + note)

    def show_areas(self, glyphs: list[Any], order: list[str]) -> None:
        api = masters_api()
        self.table.setColumnCount(len(order) + 1)
        self.table.setHorizontalHeaderLabels(
            ["Glyph", *(f"{m} (units²)" for m in order)]
        )
        self.table.setRowCount(len(glyphs))
        for row, glyph in enumerate(glyphs):
            layers = api.master_layers(glyph, order)
            areas = [
                api.ink_area(api.layer_contours(layers[m])) if m in layers else 0.0
                for m in order
            ]
            self.data[glyph.name] = areas
            self.table.setItem(row, 0, QtGui.QTableWidgetItem(glyph.name))
            for col, area in enumerate(areas, 1):
                item = QtGui.QTableWidgetItem(f"{area:,.0f}")
                item.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                self.table.setItem(row, col, item)
        self.bars.masters = order
        self.bars.groups = list(self.data.items())
        self.bars.update()


__all__ = ["MAX_SERIES", "ChartPanel"]
