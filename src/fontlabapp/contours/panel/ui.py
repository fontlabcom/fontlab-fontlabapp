# this_file: src/fontlabapp/contours/panel/ui.py
# SPDX-License-Identifier: Apache-2.0
"""The non-modal ``OutlinePanel`` base of the outline writer scripts (PythonQt).

Load it through ``fontlabapp.contours.panel.model.panel_type()``, inside FontLab
only: this module imports PythonQt at load time, like ``_component_panel``.
The plan and write kernel lives in ``fontlabapp.contours.writer``.

The panel calls ``scripting``, ``outline_writer`` and ``history`` through
their modules, never through names copied at import, so a replaced function
(for example a test double) takes effect at once.
"""

from collections.abc import Callable
from typing import Any

import fontlabapp.masters.layers.selection as layer_selection

import fontlabapp.core.history.glyphs as history  # noqa: PLR0402 - the package __getattr__ is native
import fontlabapp.contours.writer as outline_writer  # noqa: PLR0402 - the package __getattr__ is native
import fontlabapp.core.scripting as scripting  # noqa: PLR0402 - the package __getattr__ is native

from fontlabapp import _native
from fontlabapp.core import linked_metrics as links
from fontlabapp.contours.panel.model import (
    ERROR_COLOR,
    MAX_ROWS,
    _drawing,
    ink,
    muted,
    readable_palette,
)
from fontlabapp.qt.compact import _pack_form, panel_footer, panel_root
from fontlabapp.qt.help import panel_help, set_help
from fontlabapp.qt.tables.items import _change_item

QtCore, QtGui = _native("PythonQt").QtCore, _native("PythonQt").QtGui


def _moves(value: Any, targets: set) -> Any:
    """Freeze nested edit operands without retaining mutable native wrappers."""
    if isinstance(value, (tuple, list)):
        return tuple(_moves(item, targets) for item in value)
    if isinstance(value, set):
        return frozenset(value)
    if isinstance(value, (str, int, float, type(None))):
        return value
    key = scripting._native_id(value)
    targets.add(key)
    return key


class OutlinePanel(QtGui.QDialog):
    """Non-modal panel: controls, live preview table, Reload, Close, Apply.

    Subclasses set TITLE, KEY, ACTION, DONE, UNIT, HEADERS and STRUCTURAL,
    and override build_controls(), planner() and editor(). The preview
    recomputes on every control change and shows exactly what Apply would
    write. Apply stays off while any row is blocked.
    """

    MAY_CHANGE_X = True
    TITLE = ""
    KEY = ""
    ACTION = "Apply"
    DONE = "Changed"
    UNIT = "edit"
    HEADERS: tuple[str, ...] = ("Glyph · master", "Item", "Now", "After")
    STRUCTURAL = (
        False  # True: edits change node counts or order; offer the master check
    )
    SCOPE = 0  # scope at open: 0 current master, 1 all masters (structural: always 1)
    RELOAD = "Reload selection"
    WIDTH = 600
    MOVES_COMPONENTS = False

    def __init__(self, parent: Any = None) -> None:
        """Build every widget, then scan the font and the selection."""
        QtGui.QDialog.__init__(self, parent)
        readable_palette(self)
        self._connections: list[Any] = []  # filled by scripting.connect_guarded
        self.timers: list[Any] = []  # stopped when the panel closes
        self.slot_error = ""
        self.last_result: dict[str, Any] = {}
        self.glyphs: list[Any] = []
        self.facts = history.auto_facts(())
        self.form_row = 0
        self.rows = 0
        self._bases = scripting._LayerPlans()
        self._kept_layers: list[str] = []
        self.read_font()
        self.setWindowTitle(self.TITLE)
        self.build()
        self.reload()

    # -- layout
    def build(self) -> None:
        """Create every widget before any font data is read."""
        root, self.subtitle = panel_root(self, muted(self))
        self.form = QtGui.QGridLayout()
        self.form.setHorizontalSpacing(4)
        self.form.setVerticalSpacing(4)
        self.form.setColumnStretch(4, 1)
        root.addLayout(self.form)
        self.build_controls()
        self.scope = QtGui.QComboBox()
        self.scope.addItem("")
        self.scope.addItem("")
        self.scope.setCurrentIndex(1 if self.STRUCTURAL else self.SCOPE)
        self.relabel()
        self.add_row("Masters", self.scope)
        self.watch(self.scope.currentIndexChanged)
        self.compatible = QtGui.QCheckBox(outline_writer.COMPATIBLE_LABEL)
        self.compatible.setChecked(True)
        self.compatible.setVisible(self.STRUCTURAL)
        if self.STRUCTURAL:
            self.add_row("", self.compatible)
            self.watch(self.compatible.toggled)
        self.bases = QtGui.QCheckBox("Edit bases of automatic glyphs")
        self.bases.setToolTip(
            "FontLab rebuilds the automatic composites of an edited base glyph. "
            "Check their anchors and locks after Apply. "
            "Reload selection clears this tick."
        )
        self.add_row("", self.bases)
        self.watch(self.bases.toggled)
        self.build_extra(root)
        self.table = QtGui.QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(list(self.HEADERS))
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtGui.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QtGui.QAbstractItemView.NoSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QtGui.QHeaderView.Stretch)
        header.setSectionResizeMode(0, QtGui.QHeaderView.ResizeToContents)
        root.addWidget(self.table, 1)
        self.status = QtGui.QLabel()
        self.status.setWordWrap(True)
        self.status.setStyleSheet(f"color: {muted(self)};")
        self.reload_button = QtGui.QPushButton(self.RELOAD)
        self.close_button = QtGui.QPushButton("Close")
        self.apply_button = QtGui.QPushButton(self.ACTION)
        self.apply_button.setDefault(True)
        footer = panel_footer(
            self.status, (self.reload_button,), self.apply_button, self.close_button
        )
        root.addLayout(footer)
        _pack_form(self.form)
        panel_help(self)
        if self.MOVES_COMPONENTS:
            set_help(
                self.apply_button,
                self.ACTION,
                "Writes the listed changes in one Undo step. "
                + scripting.ATTACHED_HELP,
            )
        self.watch(self.reload_button.clicked, self.reload)
        self.watch(self.close_button.clicked, self.close)
        self.watch(self.apply_button.clicked, self.apply)

    def build_controls(self) -> None:
        """Subclass hook: add rows with add_row() and watch() their signals."""

    def build_extra(self, root: Any) -> None:
        """Subclass hook: add widgets between the form and the table."""

    def add_row(self, label: str, *widgets: Any) -> None:
        """Put a label and widgets on the next form row."""
        if label:
            self.form.addWidget(QtGui.QLabel(label), self.form_row, 0)
        if len(widgets) == 1:
            self.form.addWidget(widgets[0], self.form_row, 1, 1, 3)
        else:
            for column, widget in enumerate(widgets, start=1):
                self.form.addWidget(widget, self.form_row, column)
        self.form_row += 1

    def watch(self, signal: Any, callback: Callable[..., Any] | None = None) -> None:
        """Connect through the guard: an exception in a PythonQt slot can exit FontLab."""
        action = callback or self.refresh
        scripting.connect_guarded(self, signal, lambda *args: action())

    def spin(
        self, low: float, high: float, value: float, suffix: str = "", decimals: int = 0
    ) -> Any:
        """Right-aligned, watched spin box with readable text.

        `decimals` 0 gives a QSpinBox with integers (PythonQt picks overloads
        by type), more gives a QDoubleSpinBox.
        """
        box = QtGui.QDoubleSpinBox() if decimals else QtGui.QSpinBox()
        if decimals:
            box.setDecimals(decimals)
            low, high, value = float(low), float(high), float(value)
        else:
            low, high, value = int(low), int(high), int(value)
        box.setRange(low, high)
        box.setValue(value)
        box.setSuffix(suffix)
        box.setAlignment(QtCore.Qt.AlignRight)
        box.setMaximumWidth(105 if suffix else 85)
        self.watch(box.valueChanged)
        return box

    def relabel(self) -> None:
        """Keep the scope combo in step with the font."""
        self.scope.setItemText(0, f"Current master ({self.current_master})")
        self.scope.setItemText(1, f"All masters ({len(self.masters)})")

    # -- data
    def planner(self) -> outline_writer.Planner:
        """Subclass hook: return the per-layer planner. Raise ValueError on bad input."""
        raise NotImplementedError

    def selection_plan(
        self, glyph: Any, layer: Any, operation: Callable[..., list], *args: Any
    ) -> list[outline_writer.Change]:
        """Exclude the components that must stay before calculating the selection bounds."""
        selected = [s for s in layer.shapes if s.isComponent and s.selected]
        if not selected:
            return operation(layer, *args)
        kept = scripting._kept_components(
            self.package, glyph, layer, selected, self._bases.changes
        )
        if kept is None:
            raise outline_writer._LockedTarget(scripting.UNKNOWN_NOTE)
        notes = [
            outline_writer.Change(
                str(shape.shapeData.componentGlyph), "", kept[shape.id], key=shape.id
            )
            for shape in selected
            if shape.id in kept
        ]
        return notes + operation(layer, *args, attached=frozenset(kept))

    def _edit_values(self, edits: list) -> list:
        """Allow native scratch objects to be replaced with comparable values."""
        return edits

    def attachment_keys(self, plan: outline_writer.Plan) -> tuple:
        """Bind the preview to the executable rows, their sources and exact moves."""
        rows = tuple(
            (label, row.name, row.old, row.new, row.key)
            for label, row in plan.rows
            if row.edit is not None or scripting._is_kept(row.new)
        )
        work = []
        for glyph, layer, edits in plan.work:
            targets = set()
            moves = _moves(self._edit_values(edits), targets)
            for edit in edits:
                # FontLab raises when a native object is compared with text.
                if isinstance(edit, tuple) and isinstance(edit[0], str) and edit[0] == "anchors":
                    targets.update(
                        move[1] for move in edit[1]
                        if isinstance(move[0], str) and move[0] == "set"
                    )
            owners = frozenset(targets)
            work.append((
                glyph.name, layer.name, owners, scripting._native_id(glyph),
                scripting._native_id(layer), _drawing(layer, owners), moves,
            ))
        return self.scope.currentIndex, rows, tuple(work)

    def all_attached(self, plan: outline_writer.Plan) -> bool:
        """Only components that must stay are in the preview."""
        return (
            self.MOVES_COMPONENTS
            and bool(plan.rows)
            and not plan.skipped
            and all(scripting._is_kept(row.new) for _, row in plan.rows)
        )

    def editor(self) -> outline_writer.Editor:
        """Subclass hook: return the write strategy."""
        raise NotImplementedError

    def _bind_backgrounds(self, occurrences: tuple) -> None:
        """Keep selected background views out of foreground name resolution."""
        views = [item for item in occurrences if layer_selection._geometry_view(item)]
        if self.scope.currentIndex == 1 or len(views) != len(occurrences):
            layer_selection._require_foreground(occurrences)
        ids = frozenset((item.glyph.id, item.layer.id) for item in views)
        if self._background_ids is not None and ids != self._background_ids:
            layer_selection._require_foreground(occurrences)
            raise ValueError("The background changed. Reload selection.")
        self._background_ids = ids
        self._backgrounds = {
            (item.glyph.name, item.layer.name): item.layer for item in views
        }

    def _selected_layers(self) -> Any:
        """The selection of the last Reload or Apply. A scan reads the whole font."""
        if self._captured is None:
            self._captured = layer_selection._outline_selection()
        return self._captured

    def chosen_masters(self) -> list[str]:
        """Masters in scope: current or all."""
        layer_selection._require_foreground(layer_selection._editor_occurrences())
        if self.scope.currentIndex == 0:
            return [self.current_master]
        return list(self.masters)

    def options(self) -> dict[str, Any]:
        """Keyword options of collect() from the shared check boxes."""
        return {
            "compatible": self.STRUCTURAL and self.compatible.isChecked(),
            "all_masters": list(self.masters),
            "allow_bases": self.bases.isChecked(),
        }

    def read_font(self) -> None:
        """Bind to the current font and its masters."""
        self.package = scripting.current_package()
        self.package_id = self.package.id if self.package is not None else None
        self.masters = list(self.package.masters) if self.package else []
        self.current_master = self.package.master if self.package else ""

    def reload(self) -> None:
        """Scan again. A failure shows in the status line and blocks Apply."""
        try:
            self.scan()
        except Exception as error:  # noqa: BLE001 - the first scan runs in the constructor
            self.slot_error = repr(error)
            self.glyphs, self.facts = [], history.auto_facts(())
            self.refresh()
            links.tooltip(self.status, ())
            self.status.setText(f"Error: {error}")

    @scripting._selection_action()
    def scan(self) -> None:
        """Read font, selection and the auto-composite map again.

        The consent to edit bases of automatic composites belongs to the
        glyphs the user saw: a new scan clears it.
        """
        self.bases.setChecked(False)
        self.read_font()
        self.relabel()
        self.glyphs, self.facts = [], history.auto_facts(())
        if self.package is not None:
            self.glyphs = self._selected_glyphs()
            self.facts = history.scan_auto_facts(self.package)
        self._backgrounds = None
        self._background_ids = None
        self._captured = None
        self.on_reload()
        self.refresh()

    def _selected_glyphs(self) -> list[Any]:
        """The glyphs of the current selection."""
        workspace = getattr(_native("fontlab"), "flWorkspace", None)
        if workspace and getattr(workspace.instance(), "activeFontPanel", False) is None:
            rows = layer_selection._outline_selection().occurrences
            names = dict.fromkeys(row.glyph.name for row in rows)
        else:
            names = scripting.names_selected_names()
        found = (self.package.findName(n) for n in names)
        return [glyph for glyph in found if glyph is not None]

    def _follow_selection(self, selected: Any = None) -> None:
        """Preview reads the selection again, so the glyph list must follow it."""
        if self.scope.currentIndex == 1:
            self.glyphs = self._selected_glyphs()
            return
        rows = (selected or self._selected_layers()).occurrences
        self.glyphs = list({row.glyph.name: row.glyph for row in rows}.values())

    def on_reload(self) -> None:
        """Subclass hook: refresh control contents that depend on the font."""

    def intro(self) -> str:
        """Subtitle text. Names the glyphs, or says what is missing."""
        if self.package is None:
            return "Open a font first."
        if not self.glyphs:
            return "Select glyphs in the Font window, then press Reload selection."
        count = len(self.glyphs)
        names = ", ".join(g.name for g in self.glyphs[:8]) + (" …" if count > 8 else "")
        return f"{count} glyph{'s' if count != 1 else ''}: {names}"

    def changes_x(self, edits: list[Any]) -> bool:
        """Whether the planned operation can change horizontal bounds."""
        return self.MAY_CHANGE_X

    @scripting._selection_action()
    def refresh(self) -> None:
        """Recompute the plan; fill the table; enable Apply only when it is safe."""
        self.subtitle.setText(self.intro())
        self._preview_masters = []
        plan, problem = outline_writer.Plan(), ""
        if self.package is not None and self.glyphs:
            try:
                self._preview_masters = self.chosen_masters()
                plan = outline_writer.collect(
                    self.glyphs,
                    self._preview_masters,
                    self.planner(),
                    self.facts,
                    backgrounds=self._backgrounds,
                    bases=self._bases,
                    **self.options(),
                )
            except (ValueError, RuntimeError, TimeoutError) as error:
                problem = str(error)
        if plan.problems:
            problem = plan.problems[0]
        if plan.work and not problem:
            try:
                outline_writer.require_safe()
            except ValueError as error:
                problem = str(error)
        self.preview_attachments = self.attachment_keys(plan)
        self._kept_layers = plan.skipped
        self.fill(plan)
        self.apply_button.setEnabled(bool(plan.work) and not problem)
        names = [
            glyph.name
            for glyph, layer, edits in plan.work
            if links.formulas(layer) and self.changes_x(edits)
        ]
        links.tooltip(self.status, names if not problem else ())
        note = "\n" + links.preview(names) if names else ""
        self.status.setText(problem or self.summary(plan) + note)
        self.after_refresh()

    def after_refresh(self) -> None:
        """Subclass hook: update extra views after the table."""

    def summary(self, plan: outline_writer.Plan) -> str:
        """Status line when Apply is possible, or when nothing is to do."""
        notes = []
        if skipped := plan.refused + plan.skipped:
            notes.append(f"{len(skipped)} skipped: {outline_writer.shown(skipped)}")
        if plan.held:
            notes.append(
                f"{outline_writer.plural(len(plan.held), 'glyph')} held for compatibility"
            )
        tail = "".join(f" · {note}" for note in notes)
        if not plan.work:
            if self.all_attached(plan):
                return scripting._all_kept(row.new for _, row in plan.rows)
            # The table only says "Skipped"; name the first reason here.
            reason = next((c.new for _, c in plan.rows if c.edit is None), "")
            reason = reason.removeprefix("skipped: ").removesuffix(", skipped")
            if reason:
                tail += f" ({reason})" if tail else f": {reason}"
            return f"Nothing to change{tail}" if self.glyphs else ""
        return f"{outline_writer.plural(plan.edits, self.UNIT)} on {outline_writer.plural(len(plan.work), 'layer')}{tail}"

    def fill(self, plan: outline_writer.Plan) -> None:
        """Show the first MAX_ROWS rows.

        Blocked rows red, changes in the accent colour, notes (skipped
        glyphs and layers, kept shapes, rows without a change) muted.
        """
        accent = QtGui.QColor(self.palette.color(QtGui.QPalette.Link))
        alarm = QtGui.QColor(ERROR_COLOR)
        quiet = QtGui.QColor(muted(self))
        rows = plan.rows[:MAX_ROWS]
        self.rows = len(rows)
        self.table.setRowCount(len(rows))
        for row, (label, change) in enumerate(rows):
            cells = self.cells(label, change)
            for column, text in enumerate(cells):
                item = _change_item(
                    QtGui,
                    QtCore.Qt,
                    text,
                    change,
                    column == len(cells) - 1 and not scripting._is_kept(text),
                )
                item.setForeground(ink())
                if column == len(cells) - 1:
                    if change.problem:
                        color = alarm
                    else:
                        color = accent if change.edit is not None else quiet
                    item.setForeground(QtGui.QBrush(color))
                self.table.setItem(row, column, item)

    def cells(self, label: str, change: outline_writer.Change) -> list[str]:
        """Row texts for 3 columns (glyph, item, result) or 4 (with current)."""
        last = change.problem or change.new
        if len(self.HEADERS) == 3:
            return [label, change.name, last]
        return [label, change.name, change.old, last]

    # -- action
    def live_glyphs(self) -> tuple[Any, list[Any]]:
        """Re-resolve the bound font and the scanned glyphs. ValueError when stale."""
        package = scripting.current_package(self.package_id)
        if package is None:
            raise ValueError("The font changed; press Reload selection.")
        if package.master != self.current_master:
            raise ValueError("Master changed; press Reload selection.")
        if (
            self.scope.currentIndex == 1
            and list(package.masters) != self.masters
        ):
            raise ValueError("Masters changed; press Reload selection.")
        glyphs = [package.findName(glyph.name) for glyph in self.glyphs]
        if any(glyph is None or glyph.isNull for glyph in glyphs):
            raise ValueError("Glyphs changed; press Reload selection.")
        return package, glyphs

    @scripting._selection_action()
    def apply(self) -> None:
        """Plan again from live data, re-check safety, write once.

        A refusal or a failed write shows in the status line. A failure after
        history started says "use Edit > Undo".
        """
        self._captured = None
        try:
            package, glyphs = self.live_glyphs()
            outline_writer.require_safe()
            facts = history.scan_auto_facts(package)
            masters = self.chosen_masters()
            options = self.options()
            plan = outline_writer.collect(
                glyphs,
                masters,
                self.planner(),
                facts,
                backgrounds=self._backgrounds,
                bases=self._bases,
                **options,
            )
            if plan.problems:
                raise ValueError(plan.problems[0])
            if not plan.work and self.all_attached(plan):
                self.refresh()
                return
            if self.attachment_keys(plan) != self.preview_attachments:
                raise ValueError("Selection or proposed edits changed. Preview again.")
            if not plan.work:
                raise ValueError("Nothing to change.")
            result = outline_writer.apply_work(
                plan.work,
                self.TITLE,
                facts,
                self.editor(),
                allow_bases=options["allow_bases"],
                linked_geometry=not self._backgrounds,
            )
        except (ValueError, RuntimeError, TimeoutError) as error:
            self.slot_error = repr(error)
            self.refresh()
            links.tooltip(self.status, ())
            self.status.setText(f"Error: {error}")
            return
        result["skipped"] = len(plan.refused) + len(plan.skipped)
        self.last_result = result
        self.refresh()
        skipped = plan.refused + plan.skipped
        note = f" · {len(skipped)} skipped: {outline_writer.shown(skipped)}" if skipped else ""
        queued = result.get("pending_note", "")
        note += f" · {queued}" if queued else ""
        linked = result.get("linked", {})
        links.tooltip(self.status, linked)
        if linked:
            note += "\n" + links.result(linked)
        self.status.setText(
            f"{self.DONE} {outline_writer.plural(result['edits'], self.UNIT)} "
            f"on {outline_writer.plural(result['layers'], 'layer')}{note}"
        )

    def closeEvent(self, event: Any) -> None:
        """Disconnect every slot, stop timers, unregister and delete the panel."""
        scripting.close_script_dialog(self, event, self.KEY, timers=self.timers)
