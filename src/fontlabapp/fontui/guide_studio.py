# this_file: src/fontlabapp/fontui/guide_studio.py
# SPDX-License-Identifier: Apache-2.0
"""Guide Studio controls and accepted previews for the shared footer."""

from typing import Any

from PythonQt import QtCore, QtGui

from fontlabapp.guides.rewrite import studio as model
from fontlabapp.qt.compact import frameless
from fontlabapp.qt.help import set_help
from fontlabapp.qt.polish import fit_columns
from fontlabapp.studios._kerning_ui import (
    check,
    combo,
    debounce_text,
    get,
    row,
    spin,
)
from fontlabapp.ui import FlyPage


class _SelectionCheck(QtGui.QWidget):
    """Check selection when returning from the Font window, outside paint and edit callbacks."""

    def __init__(self, tab: Any) -> None:
        super().__init__(tab.widget)
        self.tab = tab
        self.hide()
        tab.shell.widget.installEventFilter(self)

    def eventFilter(self, watched: Any, event: Any) -> bool:
        tab = self.tab
        if (
            get(event.type) == QtCore.QEvent.WindowActivate
            and not tab.closed
            and tab.snapshot is not None
            and get(tab.shell.tabs.currentWidget) == tab.widget
        ):
            tab.check_selection()
        return False


class Tab(FlyPage):
    columns = ("Glyph · master", "Action", "X", "Y", "Angle °", "Name")
    dirty = False
    accepted = None
    scope = None
    _master_state = None
    editing = False
    text_timer = None
    snapshot = None
    row_limit = None
    bar_buttons: tuple = ()

    def __init__(self, shell: Any) -> None:
        super().__init__(shell.tabs)
        self.shell = shell
        self._name_controls()
        self.controls()
        self.table = QtGui.QTableWidget(0, len(self.columns), self.widget)
        self.table.setHorizontalHeaderLabels(list(self.columns))
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QtGui.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtGui.QAbstractItemView.SingleSelection)
        self.process.addWidget(frameless(self.table), 1)
        self.empty = QtGui.QLabel(self.widget)
        self.empty.setAlignment(QtCore.Qt.AlignCenter)
        self.process.addWidget(self.empty, 1)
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
            more=self.bar_buttons,
        )

    def _name_controls(self) -> None:
        """The glyphs of the last preview, at the top of the left area."""
        self.names_caption = QtGui.QLabel("Selected glyphs", self.widget)
        self.inputs.addWidget(self.names_caption)
        self.names_list = QtGui.QListWidget(self.widget)
        set_help(
            self.names_list,
            "Selected glyphs",
            "The glyphs of the last preview. Change the selection in FontLab, then "
            "preview again.",
        )
        self.inputs.addWidget(self.names_list, 1)

    def show_names(self) -> None:
        if self.snapshot is not None:
            names = self.snapshot.names
        else:  # Copy and Edit keep no snapshot: read the selection
            try:
                package = self.shell.package()
                glyphs = [] if package is None else model.guides.selected_glyphs(package)
                names = tuple(glyph.name for glyph in glyphs)
            except Exception:  # noqa: BLE001 - the status line already has the reason
                names = ()
        self.names_caption.setText(f"Selected glyphs ({len(names)})")
        self.names_list.clear()
        for name in names:
            self.names_list.addItem(name)

    def controls(self) -> None:
        self.scope = self.add_masters(
            mode="one or all", title="Master", on_change=self.replan
        )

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
            state = (masters, package.master)
            if state != self._master_state:  # never refill from on_change
                self.scope.follow(masters, package.master)
                self._master_state = state
            masters = tuple(self.scope.names())
        return model.run(
            package, *self.settings(package, masters), expected, self.snapshot
        )

    def watch_text(self, field: Any) -> None:
        def invalidate() -> None:
            self.accepted = None
            self.shell.set_status("Updating preview…")

        def refresh() -> None:
            if get(self.shell.tabs.currentWidget) == self.widget:
                self.replan()

        self.text_timer = debounce_text(self, (field,), invalidate, refresh)
        self.selection_check = _SelectionCheck(self)

    def check_selection(self) -> None:
        try:
            package = self.shell.package()
            if package is not None and self.snapshot.origin == (
                package.id,
                package.master,
                tuple(package.masters),
            ):
                if self.snapshot.names == tuple(
                    g.name for g in model.guides.selected_glyphs(package)
                ):
                    return
            message = "The selection or font changed. Preview again."
        except Exception as error:  # noqa: BLE001 - contain native reads in the event filter
            message = str(error)
        self.text_timer.stop()
        self.snapshot = self.accepted = None
        self.table.setRowCount(0)
        self.show_names()
        self.show_hint(message)
        self.shell.set_status(message)

    def replan(self, *args: Any) -> None:
        self.preview(reuse=True)

    def preview(self, *args: Any, reuse: bool = False) -> None:
        if self.text_timer is not None:
            self.text_timer.stop()
        if not reuse:
            self.snapshot = None
        self.accepted = None
        try:
            plan = self.run()
            self.snapshot = plan.snapshot
            if not self.dirty:
                self.fill(plan.rows[: self.row_limit])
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
            self.scope_note = ""
            if self.row_limit and len(plan.rows) > self.row_limit:
                eligible = sum(len(records) for _, _, records in plan.jobs)
                self.scope_note = f" Showing {self.row_limit} of {len(plan.rows)} rows. {eligible} eligible for Apply, including hidden rows."
                message += self.scope_note
        except Exception as error:  # noqa: BLE001 - contain native reads in Qt signals
            self.snapshot = None
            self.scope_note = ""
            if not self.dirty:
                self.table.setRowCount(0)
                self.show_hint("")
            message = str(error)
        self.show_names()
        self.shell.set_status(message)

    def close(self) -> None:
        self.accepted = None
        super().close()

    def apply(self) -> None:
        expected, self.accepted = self.accepted, None
        if expected is not None:
            self.snapshot = None
            self.shell.set_status("Updating guides…")
            result = self.run(expected)
            self.dirty = False
            self.preview()
            self.shell.set_status(result.message + self.scope_note)


class Copy(Tab):
    action = "Copy guides"
    help = "Copies guides to the ticked masters of selected glyphs. Replace removes target guides that the source lacks."
    domain = None

    def controls(self) -> None:
        self.source = row(
            self.widget,
            self.inputs,
            "From",
            combo(self.widget, []),
            "Read glyph guides from this master for every selected glyph.",
        )
        self.targets = row(
            self.widget,
            self.inputs,
            "To",
            QtGui.QListWidget(self.widget),
            "Tick the masters to receive guides. The source master stays unchanged.",
        )
        self.targets.setFixedHeight(140)
        self.mode = row(
            self.widget,
            self.process,
            "Mode",
            combo(self.widget, ["Add", "Replace"]),
            "Add keeps existing guides. Replace removes target guides absent from the source. Both preserve hints.",
        )
        self.scale = QtGui.QCheckBox("Scale X by advance width", self.widget)
        self.scale.setChecked(True)
        self.process.addWidget(self.scale)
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
            self.process,
            "Direction",
            combo(self.widget, model.rewrite.DIRECTIONS),
            "Remove only glyph guides in this direction. Hints stay in place.",
        )
        self.name = row(
            self.widget,
            self.process,
            "Name contains",
            QtGui.QLineEdit(self.widget),
            "Matches any part of the guide name, ignoring case. Leave blank for all names.",
        )
        self.connect(self.direction.currentIndexChanged, self.replan)
        self.watch_text(self.name)

    def settings(self, package: Any, masters: tuple) -> tuple:
        return (
            model.CLEAR,
            masters,
            (get(self.direction.currentText), get(self.name.text)),
        )


class Create(Tab):
    action = "Add guides"
    help = "Adds guides to selected glyphs or the current glyph if none are selected. Matching guides stay in place."
    row_limit = 500
    columns = ("Glyph · master", "Guide name", "Action", "X", "Y", "Angle °")
    grid_source = None

    def _page(self) -> Any:
        page = QtGui.QWidget(self.widget)
        layout = QtGui.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.process.addWidget(page)
        return page, layout

    def controls(self) -> None:
        self.kind = row(
            self.widget,
            self.process,
            "Create",
            combo(
                self.widget,
                [
                    "Grid",
                    "Perpendicular guides",
                    "Named guide",
                    "Metric reference lines",
                ],
            ),
            "Choose a grid, perpendicular guides on the first layer, a named glyph guide or each master's metric lines.",
        )
        super().controls()
        self._grid_controls()
        self._named_controls()
        self._metric_controls()
        self.named_page.hide()
        self.metric_page.hide()
        self.connect(self.kind.currentIndexChanged, self.replan)

    def _grid_controls(self) -> None:
        from fontlabapp.guides.inspect.views import GridPreview

        self.grid_page, layout = self._page()
        self.lines = row(
            self.widget,
            layout,
            "Lines",
            combo(self.widget, ["Horizontal and vertical", "Horizontal", "Vertical"]),
            "Choose which directions to add. Existing matching grid lines stay in place.",
        )
        line = QtGui.QHBoxLayout()
        layout.addLayout(line)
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
            self.connect(field.valueChanged, self.replan)
        line.addStretch(1)
        self.connect(self.lines.currentIndexChanged, self.replan)
        view = self.grid_preview = GridPreview(self.grid_page)
        view.setFixedHeight(150)
        set_help(
            view,
            "Grid preview",
            "Grid lines over the first selected glyph in the current master, framed by its ascender and descender.",
        )
        view.before_draw = self._check_grid
        view.failure_cleanup = self._paint_failed
        layout.addWidget(view)

    def _named_controls(self) -> None:
        page, layout = self._page()
        self.named_page = page
        self.font_guides = row(
            page,
            layout,
            "Font guides",
            QtGui.QLineEdit(page),
            "Names of font guides in the current master. These stay unchanged.",
        )
        self.font_guides.setReadOnly(True)
        self.guide_name = row(
            page,
            layout,
            "Name",
            QtGui.QLineEdit(page),
            "Name for the new glyph guide. Matching guides are kept.",
        )
        line = QtGui.QHBoxLayout()
        layout.addLayout(line)
        self.direction = row(
            page,
            line,
            "Direction",
            combo(page, ["Horizontal", "Vertical"]),
            "Horizontal guides use a Y position. Vertical guides use X.",
        )
        self.position = row(
            page,
            line,
            "Position",
            spin(page, -5000, 5000, 0),
            "Guide position in font units from the glyph origin.",
        )
        self.watch_text(self.guide_name)
        self.connect(self.direction.currentIndexChanged, self.replan)
        self.connect(self.position.valueChanged, self.replan)

    def _metric_controls(self) -> None:
        page, layout = self._page()
        self.metric_page = page
        line = QtGui.QHBoxLayout()
        layout.addLayout(line)
        self.metric_checks = {}
        for label, _ in model.guides.METRICS:
            box = check(
                page,
                line,
                label,
                True,
                help=f"Add a horizontal guide at {label} plus the offset for each target master.",
            )
            self.metric_checks[label] = box
            self.connect(box.toggled, self.replan)
        self.offset = row(
            page,
            layout,
            "Offset",
            spin(page, -2000, 2000, 0),
            "Move the selected lines up or down by this many font units.",
        )
        self.connect(self.offset.valueChanged, self.replan)

    def _check_grid(self) -> None:
        from fontlabapp.guides.inspect.sources import shape_source

        if self.grid_source is None:
            return
        package = self.shell.package()
        if package is None:
            raise ValueError("Open a font first.")
        names = self.grid_source[2]
        if self.grid_source != (
            package.id,
            package.master,
            names,
            model.guides.metric_values(package, package.master),
            shape_source(package, names, [package.master], geometry=True),
        ):
            raise ValueError("The grid source changed. Preview again.")

    def check_selection(self) -> None:
        super().check_selection()
        if self.snapshot is None:
            self._clear_preview()

    def _clear_preview(self) -> None:
        self.font_guides.clear()
        self.grid_source = None
        if self.grid_preview.records:
            self.grid_preview.set_content(None, 0, [], (-250, 750))

    def _paint_failed(self, error: str) -> None:
        self.accepted = None
        self.snapshot = None
        self._clear_preview()
        self.table.setRowCount(0)
        self.shell.set_status(error)

    def close(self) -> None:
        self.grid_preview.before_draw = self.grid_preview.failure_cleanup = None
        self._clear_preview()
        super().close()

    def run(self, expected: tuple | None = None) -> model.Plan:
        kind = get(self.kind.currentIndex)
        self.scope.widget.setEnabled(kind != 1)
        self.grid_page.setVisible(kind == 0)
        self.named_page.setVisible(kind == 2)
        self.metric_page.setVisible(kind == 3)
        self._clear_preview()
        plan = super().run(expected)
        if plan.grid_content is not None:
            self.grid_source = plan.grid_source
            self.grid_preview.set_content(*plan.grid_content)
        if kind == 2:
            self.font_guides.setText(", ".join(plan.font_names) or "None")
            self.font_guides.setCursorPosition(0)
        return plan

    def settings(self, package: Any, masters: tuple) -> tuple:
        kind = get(self.kind.currentIndex)
        if kind == 1:
            return model.PERP, (), ()
        if kind == 2:
            return (
                model.NAMED,
                masters,
                (
                    get(self.direction.currentIndex),
                    get(self.position.value),
                    get(self.guide_name.text).strip(),
                ),
            )
        if kind == 3:
            labels = tuple(
                name for name, box in self.metric_checks.items() if box.isChecked()
            )
            return model.METRIC, masters, (labels, get(self.offset.value))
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
        line = QtGui.QHBoxLayout()  # + and − of the table stay at the table
        self.process.addLayout(line)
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
            if title == "Revert":
                self.bar_buttons = (button,)
                self.revert_button = button
            else:
                line.addWidget(button)
            if title == "Add guide":
                self.add_button = button
                button.setEnabled(False)
        line.addStretch(1)

    def changed(self, *args: Any) -> None:
        self.show_hint("" if get(self.table.rowCount) else self.start_hint)
        self.dirty = True
        self.accepted = None
        self.scope.widget.setEnabled(False)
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
            self.scope.widget.setEnabled(True)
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
