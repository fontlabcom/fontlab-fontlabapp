# this_file: src/fontlabapp/fontui/guide_studio.py
# SPDX-License-Identifier: Apache-2.0
"""Guide Studio controls and accepted previews for the shared footer."""

from typing import Any

from PythonQt import QtCore, QtGui

from fontlabapp.fontui.lifecycle import Owned
from fontlabapp.guides.rewrite import studio as model
from fontlabapp.qt.compact import frameless
from fontlabapp.qt.help import set_help
from fontlabapp.qt.polish import fit_columns
from fontlabapp.studios._kerning_ui import SCOPE_HELP, combo, get, row, spin


class Tab(Owned):
    columns = ("Glyph · master", "Action", "X", "Y", "Angle °", "Name")
    dirty = False
    accepted = None
    scope = None
    editing = False

    def __init__(self, shell: Any) -> None:
        super().__init__(shell.tabs)
        self.shell = shell
        self.controls()
        self.table = QtGui.QTableWidget(0, len(self.columns), self.widget)
        self.table.setHorizontalHeaderLabels(list(self.columns))
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QtGui.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtGui.QAbstractItemView.SingleSelection)
        self.layout.addWidget(frameless(self.table), 1)
        self.empty = QtGui.QLabel(self.widget)
        self.empty.setAlignment(QtCore.Qt.AlignCenter)
        self.layout.addWidget(self.empty, 1)
        self.empty.hide()
        if self.editing:
            self.connect(self.table.itemChanged, self.changed)
            help_text = "Edit X and Y in font units, angle in degrees or name for the first selected glyph. Each master will match its rows."
        else:
            self.table.setEditTriggers(QtGui.QAbstractItemView.NoEditTriggers)
            help_text = "Lists guide changes by selected glyph and master. Positions are in font units and angles in degrees."
        set_help(self.table, "Glyph guides", help_text)
        shell.set_actions(
            self,
            refresh=self.preview,
            preview=self.preview,
            apply=self.apply,
            apply_label=self.action,
            ready=lambda: self.accepted is not None,
            dirty=lambda: self.dirty,
        )

    def controls(self) -> None:
        self.scope = row(
            self.widget,
            self.layout,
            "Masters",
            combo(self.widget, ["Current master", "All masters"]),
            SCOPE_HELP,
        )
        self.connect(self.scope.currentIndexChanged, self.preview)

    def show_hint(self, text: str) -> None:
        self.empty.setText(text)
        self.empty.setVisible(bool(text))
        self.table.setVisible(not text)

    def fill(self, rows: list) -> None:
        table = self.table
        previous = table.blockSignals(True)
        try:
            table.setRowCount(0)
            table.setRowCount(len(rows))
            for index, cells in enumerate(rows):
                self.set_row(index, cells)
            fit_columns(table)
        finally:
            table.blockSignals(previous)

    def set_row(self, index: int, cells: tuple) -> None:
        for column, cell in enumerate(cells):
            item = QtGui.QTableWidgetItem(str(cell))
            if self.editing and not column:
                item.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsSelectable)
            self.table.setItem(index, column, item)

    def run(self, expected: tuple | None = None) -> model.Plan:
        package = self.shell.package()
        if package is None:
            raise ValueError("Open a font first.")
        masters = tuple(package.masters)
        if self.scope is not None:
            self.scope.setItemText(0, f"Current master ({package.master})")
            self.scope.setItemText(1, f"All masters ({len(masters)})")
            if not get(self.scope.currentIndex):
                masters = (package.master,)
        return model.run(package, *self.settings(package, masters), expected)

    def preview(self, *args: Any) -> None:
        self.accepted = None
        try:
            plan = self.run()
            if not self.dirty:
                self.fill(plan.rows)
                self.show_hint("" if plan.rows else plan.empty)
            if plan.jobs and not plan.blocked:
                self.accepted = plan.facts
            count = len(plan.jobs)
            change = (
                f"{model.plural(count, 'layer')} will change."
                if count
                else "Nothing to change."
            )
            message = plan.blocked or f"{plan.message} {change}".strip()
        except Exception as error:  # noqa: BLE001 - contain native reads in Qt signals
            if not self.dirty:
                self.table.setRowCount(0)
                self.show_hint("")
            message = str(error)
        self.shell.set_status(message)

    def close(self) -> None:
        self.accepted = None
        super().close()

    def apply(self) -> None:
        expected, self.accepted = self.accepted, None
        if expected is not None:
            self.shell.set_status("Updating guides…")
            result = self.run(expected)
            self.dirty = False
            self.preview()
            self.shell.set_status(result.message)


class Copy(Tab):
    action = "Copy guides"
    help = "Copies guides to the ticked masters of selected glyphs. Replace removes target guides that the source lacks."
    domain = None

    def controls(self) -> None:
        self.source = row(
            self.widget,
            self.layout,
            "From",
            combo(self.widget, []),
            "Read glyph guides from this master for every selected glyph.",
        )
        self.targets = row(
            self.widget,
            self.layout,
            "To",
            QtGui.QListWidget(self.widget),
            "Tick the masters to receive guides. The source master stays unchanged.",
        )
        self.targets.setFixedHeight(78)
        self.mode = row(
            self.widget,
            self.layout,
            "Mode",
            combo(self.widget, ["Add", "Replace"]),
            "Add keeps existing guides. Replace removes target guides absent from the source. Both preserve hints.",
        )
        self.scale = QtGui.QCheckBox("Scale X by advance width", self.widget)
        self.scale.setChecked(True)
        self.layout.addWidget(self.scale)
        set_help(
            self.scale,
            "Scale X by advance width",
            "Adjusts X positions and angles for the target width. Skips nonpositive widths.",
        )
        for signal in (
            self.source.currentIndexChanged,
            self.targets.itemChanged,
            self.mode.currentIndexChanged,
            self.scale.toggled,
        ):
            self.connect(signal, self.preview)

    def settings(self, package: Any, masters: tuple) -> tuple:
        domain = (package.id, masters, package.master)
        self.source.blockSignals(True)
        self.targets.blockSignals(True)
        try:
            if domain != self.domain:
                self.source.clear()
                self.source.addItems(list(masters))
                if package.master in masters:
                    self.source.setCurrentIndex(masters.index(package.master))
                self.targets.clear()
                for master in masters:
                    item = QtGui.QListWidgetItem(master)
                    item.setCheckState(QtCore.Qt.Checked)
                    self.targets.addItem(item)
                self.domain = domain
            source = get(self.source.currentText)
            targets = []
            for index, master in enumerate(masters):
                item = self.targets.item(index)
                flags = QtCore.Qt.ItemIsUserCheckable | QtCore.Qt.ItemIsSelectable
                item.setFlags(
                    flags if source == master else flags | QtCore.Qt.ItemIsEnabled
                )
                if source != master and get(item.checkState) == QtCore.Qt.Checked:
                    targets.append(master)
        finally:
            self.source.blockSignals(False)
            self.targets.blockSignals(False)
        return (
            model.COPY,
            tuple(targets),
            (source, bool(get(self.mode.currentIndex)), self.scale.isChecked()),
        )


class Clear(Tab):
    action = "Remove guides"
    help = "Removes the matching guides shown for selected glyphs. Hints and other guides stay in place."
    columns = ("Glyph · master", "Remove", "X", "Y", "Angle °", "Name")

    def controls(self) -> None:
        super().controls()
        self.direction = row(
            self.widget,
            self.layout,
            "Direction",
            combo(self.widget, model.rewrite.DIRECTIONS),
            "Remove only glyph guides in this direction. Hints stay in place.",
        )
        self.name = row(
            self.widget,
            self.layout,
            "Name contains",
            QtGui.QLineEdit(self.widget),
            "Matches any part of the guide name, ignoring case. Leave blank for all names.",
        )
        self.connect(self.direction.currentIndexChanged, self.preview)
        self.connect(self.name.textChanged, self.preview)

    def settings(self, package: Any, masters: tuple) -> tuple:
        return (
            model.CLEAR,
            masters,
            (get(self.direction.currentText), get(self.name.text)),
        )


class Create(Tab):
    action = "Add guides"
    help = "Adds the grid to the selected glyphs or perpendicular and centre guides to the first selected layer."
    columns = ("Glyph · master", "Guide name", "Action", "X", "Y", "Angle °")

    def controls(self) -> None:
        self.kind = row(
            self.widget,
            self.layout,
            "Create",
            combo(self.widget, ["Grid", "Perpendicular guides"]),
            "Add a grid to selected glyphs or use selected nodes and component centres on the first selected layer.",
        )
        super().controls()
        self.lines = row(
            self.widget,
            self.layout,
            "Lines",
            combo(self.widget, ["Horizontal and vertical", "Horizontal", "Vertical"]),
            "Choose which directions to add. Existing matching grid lines stay in place.",
        )
        line = QtGui.QHBoxLayout()
        self.layout.addLayout(line)
        self.numbers = []
        for title, low, high, default, text in (
            (
                "Origin",
                -5000,
                5000,
                0,
                "Position of the first grid line in font units.",
            ),
            ("Step", 1, 5000, 100, "Distance between grid lines in font units."),
            ("Count", 1, 100, 5, "Number of lines in each chosen direction."),
        ):
            field = row(
                self.widget, line, title, spin(self.widget, low, high, default), text
            )
            field.setMaximumWidth(80)
            self.numbers.append(field)
            self.connect(field.valueChanged, self.preview)
        line.addStretch(1)
        self.connect(self.lines.currentIndexChanged, self.preview)
        self.connect(self.kind.currentIndexChanged, self.preview)

    def settings(self, package: Any, masters: tuple) -> tuple:
        perpendicular = get(self.kind.currentIndex)
        for field in (self.scope, self.lines, *self.numbers):
            field.setEnabled(not perpendicular)
        if perpendicular:
            return model.PERP, (), ()
        return (
            model.GRID,
            masters,
            (get(self.lines.currentIndex), *(get(n.value) for n in self.numbers)),
        )


class Edit(Tab):
    action = "Apply edits"
    help = "Updates the first selected glyph in each listed master. A master left with no rows loses all its glyph guides."
    columns = ("Master", "X", "Y", "Angle °", "Name")
    start_hint = "Click Add guide to start the list."
    editing = True
    original = None

    def controls(self) -> None:
        super().controls()
        line = QtGui.QHBoxLayout()
        self.layout.addLayout(line)
        for title, callback, text in (
            (
                "Add guide",
                self.add,
                "Adds a horizontal guide row for the current master or the first editable master.",
            ),
            (
                "Delete selected",
                self.delete,
                "Drops the selected guide row. The font stays unchanged until you apply.",
            ),
            (
                "Revert",
                self.revert,
                "Discards all edits in this table and reads the first selected glyph again.",
            ),
        ):
            button = QtGui.QPushButton(title, self.widget)
            set_help(button, title, text)
            self.connect(button.clicked, callback)
            line.addWidget(button)
            if title == "Add guide":
                self.add_button = button
                button.setEnabled(False)
        line.addStretch(1)

    def changed(self, *args: Any) -> None:
        self.show_hint("" if get(self.table.rowCount) else self.start_hint)
        self.dirty = True
        self.accepted = None
        self.scope.setEnabled(False)
        self.shell.set_status("Preview the edited guides before applying.")

    def add(self, *args: Any) -> None:
        index = get(self.table.rowCount)
        self.table.setRowCount(index + 1)
        self.set_row(index, (self.default_master, 0, 0, 0, "new guide"))
        self.table.setCurrentCell(index, 2)

    def delete(self, *args: Any) -> None:
        index = get(self.table.currentRow)
        if index >= 0:
            self.table.removeRow(index)
            self.changed()

    def revert(self, *args: Any) -> None:
        self.dirty = False
        self.preview()

    def settings(self, package: Any, masters: tuple) -> tuple:
        if not self.dirty:
            return model.EDIT, masters, (None,)
        rows = tuple(
            tuple(get(self.table.item(i, j).text) for j in range(5))
            for i in range(get(self.table.rowCount))
        )
        return model.EDIT, masters, (rows,)

    def run(self, expected: tuple | None = None) -> model.Plan:
        if not self.dirty:
            self.add_button.setEnabled(False)
            self.scope.setEnabled(True)
        plan = super().run(expected)
        if self.dirty and plan.facts[:-1] != self.original:
            raise ValueError(
                "The selection or guides changed. Revert to read them again."
            )
        if not self.dirty:
            self.original = plan.facts[:-1]
            self.default_master = plan.default_master
            self.add_button.setEnabled(bool(self.default_master))
            if self.default_master:
                plan.empty = self.start_hint
        return plan
