# this_file: src/fontlabapp/studios/vertical_metrics/overview.py
# SPDX-License-Identifier: Apache-2.0
"""Compare masters in font order and activate a row only while its report is current."""

from typing import Any

from PythonQt import QtCore, QtGui

from fontlabapp.core.scripting import masters_api
from fontlabapp.qt.help import set_help

from .._kerning import Tool
from .._kerning_ui import Panel, get
from ._shared import fontlab


def _domain(package: Any) -> tuple:
    axes = tuple((a.name, a.tag, a.shortName) for a in package.axes)
    return tuple(package.masters), package.master, axes


class OverviewPanel(Panel):
    """The original Masters Overview with no editable cells or sorting."""

    BAR_STATUS = True

    def __init__(self, tool: Tool) -> None:
        super().__init__(tool)
        titles = [
            "Master",
            "Location",
            *(name for name, _ in masters_api().METRICS),
            "Italic angle",
        ]
        self.view = QtGui.QTableWidget(0, len(titles), self.widget)
        self.view.setHorizontalHeaderLabels(titles)
        self.view.horizontalHeader().setSectionResizeMode(
            QtGui.QHeaderView.ResizeToContents
        )
        self.view.setSelectionBehavior(QtGui.QAbstractItemView.SelectRows)
        self.view.setAccessibleName("Master overview")
        self.layout.addWidget(self.view, 1)
        hint = "Double-click a row to make that master current. Bold numbers differ between masters."
        set_help(self.view, "Master overview", hint)
        self.view.cellDoubleClicked.connect(self.contain(self.make_current))
        tool.shell.set_actions(
            self.widget, refresh=self.reload_view, primary="refresh"
        )
        self.snapshot: tuple | None = None

    def clear(self) -> None:
        self.snapshot = None
        self.view.setRowCount(0)

    def capture(self) -> tuple:
        package = self.tool.shell.package()
        domain = _domain(package)
        masters, current, _ = domain
        if current not in masters or len(set(masters)) != len(masters):
            raise ValueError(
                "Invalid current master or master order. Refresh the overview."
            )
        rows = masters_api().overview(package)
        if _domain(self.tool.shell.package()) != domain:
            raise ValueError("Masters changed during the read. Refresh the overview.")
        return domain, rows

    def refresh(self) -> None:
        self.clear()
        if self.tool.package is None:
            self.subtitle.setText("Open a font first.")
            return
        domain, rows = self.capture()
        _, current, axes = domain
        names = ", ".join(f"{name} ({tag})" for name, tag, _ in axes) or "no axes"
        self.subtitle.setText(f"{len(rows)} masters · {names}")
        varies = {c for c in range(2, 7) if len({r[c] for r in rows}) > 1}
        accent = QtGui.QBrush(
            get(self.view.palette).color(QtGui.QPalette.Active, QtGui.QPalette.Link)
        )
        self.view.setRowCount(len(rows))
        for index, row in enumerate(rows):
            active = row[0] == current
            name = row[0] + ("  (current)" if active else "")
            cells = (name, row[1], *(f"{v:g}" for v in row[2:6]), f"{row[6]:g}°")
            for column, text in enumerate(cells):
                item = QtGui.QTableWidgetItem(text)
                item.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsSelectable)
                if column >= 2:
                    item.setTextAlignment(
                        int(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                    )
                if column in varies or (column == 0 and active):
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                if column in varies:
                    item.setForeground(accent)
                self.view.setItem(index, column, item)
        self.snapshot = domain, rows

    def make_current(self, row: int, column: int) -> None:
        shell = self.tool.shell
        if self.snapshot is None or not 0 <= row < len(self.snapshot[1]):
            raise ValueError("Refresh the overview first.")
        if any(a["dirty"] and a["dirty"]() for a in shell._actions.values()):
            self.tool.say("Apply or revert staged edits before switching masters.")
            return
        if (
            _domain(shell.package()) != self.snapshot[0]
            or self.capture() != self.snapshot
        ):
            raise ValueError("Master data changed. Refresh the overview first.")
        master = self.snapshot[1][row][0]
        shell.package().setMaster(master, True)
        fontlab.UpdateAll()
        if shell.package().master != master:
            raise ValueError("Could not switch masters. Refresh the overview.")
        self.tool.reload()
        if self.tool.preview is not None:
            self.tool.preview.set_layer(master)
