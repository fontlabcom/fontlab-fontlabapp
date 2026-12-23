# this_file: src/fontlabapp/glyphs/identity_tools/glyph_labels/select_by_mark.py
# SPDX-License-Identifier: Apache-2.0
# Adapted from Apache-2.0 FontLab samples; provenance in migration.json.
# FLM: Names · Select by Mark
"""Select glyphs in the Font window by their mark colour.

What it does:
    Lists every mark colour used in the font (and unmarked glyphs) with a
    swatch and a count. Pick one or more rows and click Select, or double-click
    a row. Optionally add to the current selection. Nothing in the font changes.

How it works:
    Group the current font's glyphs by native mark value, then draw swatches
    and counts. Selection goes through the shared Names panel source guard.

Why this design:
    Colour groups can identify a work batch without requiring a persistent
    naming convention.

How to use:
    Run Names > Select by Mark. Pick one or more rows and press Select, or
    double-click a row. Enable Add to the current selection when the old
    selection must remain.

Benefit:
    Turn existing mark colours into a Font-window selection while keeping the
    stored marks unchanged.
"""

from typing import Any

import fontlab
import PythonQt as qt

from fontlabapp.core.scripting import (
    names_dialog_type,
    names_font_window_selection,
    names_snapshot_refresh,
)
from fontlabapp.qt.help import set_help
from fontlabapp.qt.properties import value as qt_value

QtCore, QtGui = qt.QtCore, qt.QtGui

TITLE = "Select by Mark"
KEY = "names_select_by_mark"
HUES = [
    (15, "red"),
    (45, "orange"),
    (70, "yellow"),
    (160, "green"),
    (200, "teal"),
    (255, "blue"),
    (290, "purple"),
    (335, "pink"),
    (361, "red"),
]


# ---------------------------------------------------------------- font access
def font_marks() -> list[tuple[str, int]]:
    """[(glyph name, mark)] for the current font, in font order."""
    font = fontlab.CurrentFont()
    return [(g.name, int(g.mark or 0)) for g in font.glyphs] if font is not None else []


def font_window_selection() -> list[str]:
    """Read exact Font window selection through the shared helper, no fallback."""
    return names_font_window_selection()


# ---------------------------------------------------------------- core
def mark_color(mark: int, lightness: int = 150) -> Any | None:
    """The QColor FontLab shows for a mark value, or None for no mark."""
    if mark <= 0:
        return None
    if mark <= 360:
        return QtGui.QColor.fromHsl(mark - 1, 200, lightness)
    grey = min(255, lightness // 2 + max(0, mark - 1000) // 2)
    return QtGui.QColor(grey, grey, grey)


def mark_label(mark: int) -> str:
    """Describe native mark hue or grey value; zero means unmarked."""
    if mark <= 0:
        return "Unmarked"
    if 1000 <= mark <= 1255:
        return f"Grey {mark - 1000}"
    if mark > 360:
        return f"Mark {mark}"  # FontGate defines only hues 1-360 and greys 1000-1255.
    hue = mark - 1
    return (
        next(name for limit, name in HUES if hue < limit).capitalize()
        + f" (hue {hue}°)"
    )


def groups(marks: list[tuple[str, int]]) -> list[tuple[int, list[str]]]:
    """[(mark, [names])], marked colours by hue first, unmarked last."""
    out = {}
    for name, mark in marks:
        out.setdefault(mark, []).append(name)
    return sorted(out.items(), key=lambda item: (item[0] == 0, item[0]))


# ---------------------------------------------------------------- GUI
def swatch(mark: int, size: int = 16) -> Any:
    """Paint a native mark icon; always release the owned painter."""
    pixmap = QtGui.QPixmap(size, size)
    pixmap.fill(QtGui.QColor(0, 0, 0, 0))
    painter = QtGui.QPainter(pixmap)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        color = mark_color(mark)
        if color is None:
            painter.setPen(
                QtGui.QPen(
                    QtGui.QBrush(QtGui.QColor(128, 128, 128)),
                    1.0,
                    QtCore.Qt.DashLine,
                ),
            )
            painter.drawRoundedRect(QtCore.QRectF(1, 1, size - 2, size - 2), 4, 4)
        else:
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QBrush(color))
            painter.drawRoundedRect(QtCore.QRectF(0, 0, size, size), 4, 4)
    finally:
        painter.end()
    return QtGui.QIcon(pixmap)


class SelectByMark(names_dialog_type()):
    uses_page = True

    def __init__(self, parent: Any = None) -> None:
        """Build original controls; refresh once and retain only owned resources."""
        super().__init__(parent, TITLE, KEY)
        self.groups = []
        root = self.root

        self.table = self.make_table(["Mark", "Glyphs", "Examples"])
        self.table.setIconSize(QtCore.QSize(16, 16))
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QtGui.QHeaderView.Interactive)
        header.setSectionResizeMode(0, QtGui.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QtGui.QHeaderView.ResizeToContents)
        header.setStretchLastSection(True)
        root.addWidget(self.table, 1)
        set_help(
            self.table,
            "Marks in the font",
            "Choose one or more colours to select every matching glyph. Double-click one row to select that group immediately.",
        )

        self.add = QtGui.QCheckBox("Add to selection")
        self.options = QtGui.QHBoxLayout()
        self.options.addWidget(self.add)
        self.options.addStretch(1)
        root.insertLayout(0, self.options)
        set_help(
            self.add,
            "Add to selection",
            "Keep the glyphs already selected in the Font window. With this off, the matching glyphs replace the selection.",
        )

        self.select_button = self.apply_button

        self._connect(
            self.table.cellDoubleClicked,
            lambda row, *a: self.select_rows([row]),
        )
        self._connect(self.select_button.clicked, lambda *a: self.select_rows())
        self._connect(self.reload_button.clicked, lambda *a: self.reload())
        self._connect(self.close_button.clicked, lambda *a: self.close())
        self.reload()

    @names_snapshot_refresh
    def reload(self) -> None:
        """Rescan the current font; render complete rows before enabling selection."""
        marks = font_marks()
        self.groups = groups(marks)
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(self.groups))
        for row, (mark, names) in enumerate(self.groups):
            label = QtGui.QTableWidgetItem(swatch(mark), mark_label(mark))
            count = QtGui.QTableWidgetItem(str(len(names)))
            count.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            sample = QtGui.QTableWidgetItem(
                " ".join(names[:6]) + (" …" if len(names) > 6 else ""),
            )
            sample.setForeground(
                QtGui.QBrush(qt_value(self, "palette").color(QtGui.QPalette.Link))
            )
            for column, item in enumerate((label, count, sample)):
                self.table.setItem(row, column, item)
        self.table.setSortingEnabled(True)
        self.select_button.setEnabled(bool(self.groups))
        marked = sum(len(names) for mark, names in self.groups if mark)
        self.found = (
            f"{len(self.groups)} mark value{'s' if len(self.groups) != 1 else ''} · "
            f"{marked} of {len(marks)} glyphs have marks"
            if marks
            else "Open a font first."
        )
        self.status.setText(self.found)

    def names_of(self, rows: list[int]) -> list[str]:
        """The glyphs of the mark groups shown in these table rows."""
        return [
            name
            for row in rows
            if 0 <= row < len(self.groups)
            for mark, names in self.groups
            if mark_label(mark) == qt_value(self.table.item(row, 0), "text")
            for name in names
        ]

    def chosen_rows(self) -> list[int]:
        """The rows the user selected, from top to bottom."""
        return sorted(
            {index.row() for index in self.table.selectionModel().selectedRows()},
        )

    def select_rows(self, rows: list[int] | None = None) -> None:
        """Select requested mark groups; optionally add current selection."""
        self.ensure_snapshot()
        if rows is None:
            rows = self.chosen_rows()
        rows = [
            next(
                index
                for index, (mark, _) in enumerate(self.groups)
                if mark_label(mark) == qt_value(self.table.item(row, 0), "text")
            )
            for row in rows
            if 0 <= row < len(self.groups)
        ]
        names = [
            name
            for row in rows
            if 0 <= row < len(self.groups)
            for name in self.groups[row][1]
        ]
        if not names:
            self.status.setText("Pick at least one row first.")
            return
        count = len(self.select_names(names, add=self.add.isChecked()))
        self.last_result = {
            "marks": [self.groups[r][0] for r in rows],
            "names": names,
            "selected": count,
        }
        self.status.setText(f"Selected {count} glyph{'s' if count != 1 else ''}")


def main() -> Any:
    """Open Glyph Labels at Select by Mark."""
    from fontlabapp.studios.glyph_labels.app import show

    return show(tab=TITLE)


if __name__ == "__main__":
    main()
