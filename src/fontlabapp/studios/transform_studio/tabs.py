# this_file: src/fontlabapp/studios/transform_studio/tabs.py
# SPDX-License-Identifier: Apache-2.0
"""The three Transform Studio tabs (Transform, Slant, Rotate & reflect) and the shared ``Tab`` base.

What: each tab is a ``FlyPage`` over the shared ``Studio`` state. Left: the
glyphs and the masters. Middle: the settings and a sortable ``GlyphTable`` of
the last plan, one row per change, or one row per skipped layer with its note.
Right: the safety options (bases where the original script offered it, hinted
layers, hint removal). Choosing a row, a glyph or a master shows it in the
preview. The bar's Preview plans, fills the table and draws the planned outline
as a ghost (``preview.set_overlay``) without writing; its last button writes
one labelled Undo step. Hinted layers are skipped unless "Edit hinted layers
anyway" is ticked or their hints are removed.
Why: one window replaces six Scriptmix ``Scripts/Contours`` tools (Phase D A6).
``Tab`` and the field helpers are reused by ``fontlabapp.studios.align_nudge.tabs``.
"""

from collections.abc import Callable, Sequence
from typing import Any, NamedTuple

from PythonQt import QtGui

import fontlabapp.fontui as fontui
from fontlabapp.core import linked_metrics as links
from fontlabapp.core.scripting import ATTACHED_HELP, _all_kept
from fontlabapp.qt.help import set_help
from fontlabapp.ui import FlyPage

from .._kerning_ui import AUTO_BASES_HELP, HINTED_HELP
from .._kerning_ui import button as _button
from .._kerning_ui import check as _check
from .._kerning_ui import combo, row
from . import model
from .geometry import plural, simulate
from .session import Planner, Row, Studio, _skipped, no_change

PLAN_COLUMNS = ("Glyph", "Master", "Item", "Before", "After", "Note")
GAP = 6  # between the controls of one line, px
TABLE_WIDTH = 480  # least width of the settings and the table, px
ALLOW_BASES_LABEL = "Edit bases of auto glyphs anyway"
ALLOW_HINTED_LABEL = "Edit hinted layers anyway"
COMPATIBLE_LABEL = "Keep masters compatible"
REFRESH_HELP = (
    "Reads the masters again. Choose Use font selection to replace the glyph names."
)


def _combo(
    owner: Any,
    layout: Any,
    label: str,
    items: Sequence[str],
    index: int = 0,
    help: str = "",
) -> Any:
    box = combo(owner, items)
    box.setCurrentIndex(index)
    return row(owner, layout, label, box, help)


def _dspin(owner: Any, layout: Any, label: str, bounds: tuple[float, float], value: float,
           decimals: int = 2, suffix: str = "", help: str = "") -> Any:  # fmt: skip
    spin = QtGui.QDoubleSpinBox(owner)
    spin.setDecimals(decimals)
    spin.setRange(*bounds)
    spin.setValue(value)
    spin.setMaximumWidth(105 if suffix else 85)
    if suffix:
        spin.setSuffix(suffix)
    return row(owner, layout, label, spin, help)


def _get(value: Any) -> Any:
    return value() if callable(value) else value


def _number(spin: Any) -> float:
    return float(_get(spin.value))


def _index(box: Any) -> int:
    return int(_get(box.currentIndex))


def _on(box: Any) -> bool:
    return bool(_get(box.isChecked))


def records(rows: Sequence[Row]) -> list[tuple[str, str, tuple[str, ...]]]:
    """Table rows: one per change, or one per layer without changes."""
    out = []
    for row in rows:
        if row.attached:
            components = (s for s in row.snap.shapes if s.component)
            attached = {identity: note for _, identity, note in row.attached}
            for number, shape in enumerate(components, 1):
                if shape.component_id not in attached:
                    continue
                name = f"component {number}"
                if shape.base:
                    name = f"{shape.base} ({name})"
                item = (row.master, name, "", "", attached[shape.component_id])
                out.append((row.glyph, row.master, item))
        if not row.changes and not row.attached:
            out.append(
                (
                    row.glyph,
                    row.master,
                    (row.master, "", "", "", row.note or "no change"),
                )
            )
        for change in row.changes:
            note = change.problem or row.note
            out.append(
                (
                    row.glyph,
                    row.master,
                    (row.master, change.name, change.old, change.new, note),
                )
            )
    return out


class Gate:
    """Whether the bar may apply: ``GlyphTargets.writes`` switches it as it would a button."""

    def __init__(self, changed: Callable[[], Any]) -> None:
        self.enabled, self.changed = True, changed

    def setEnabled(self, enabled: bool) -> None:  # the Qt name
        if bool(enabled) != self.enabled:
            self.enabled = bool(enabled)
            self.changed()

    def isEnabled(self) -> bool:  # the Qt name
        return self.enabled


class Operation(NamedTuple):
    """One thing a tab can preview and apply; ``controls`` show only while it is chosen."""

    subject: str  # "smart slant", in the help texts
    planner: Callable[[], Planner]
    action: str  # the Undo name and, capitalized, the Apply button
    controls: tuple = ()

    @property
    def label(self) -> str:
        return self.action[0].upper() + self.action[1:]


class Tab:
    """A tab bound to the studio: glyphs and masters, the settings, a result table, safety options.

    ``page`` is the ``FlyPage``. Subclasses fill the middle in ``controls`` and
    name what the bar previews and applies with ``set_operations``.
    """

    #: Whether the tab moves whole layers, so composites need ``scripting._composite_note``.
    WHOLE_LAYER = False

    COMPONENTS = False
    COLUMNS: Sequence[str] = PLAN_COLUMNS
    BASES = True  # False where the original script never offered the bases opt-in
    WRITES = True  # False for a tab that only reads: one master, no safety options
    COMPATIBLE_HELP = ""  # the help of "Keep masters compatible" where a tab offers it
    REMOVE_HINTS = True
    TABLE_HELP = ""
    WIDTH = TABLE_WIDTH
    table: Any = None

    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.app = studio.APP
        self._preview_action = ""
        self._preview_attachments: tuple | None = None
        self.page = FlyPage(None, say=studio.say)
        self.widget, self.layout = self.page.widget, self.page.process
        # The window takes its first width from this: every column of a result shows.
        self.page.areas["process"].setMinimumWidth(self.WIDTH)
        self.gate = Gate(studio.shell._update_actions)
        self.operations: tuple[Operation, ...] = ()
        self.lines: list[Any] = []
        self.rows: list[Any] = []
        self.records: list[tuple[str, str | None, tuple[Any, ...]]] = []
        if not studio.views and studio.shell.package() is not None:
            try:
                studio.use_selection()
            except (RuntimeError, ValueError, TimeoutError):
                studio.say("Could not read the selection. Type the glyph names here.")
        self.build_inputs()
        if self.WRITES:
            self.build_extras()
        self.controls()
        for line in self.lines:
            line.addStretch(1)
        if self.COMPONENTS:
            for signal in (self.glyphs_field.textChanged, self.all_masters.toggled):
                signal.connect(lambda *args: self.reset_selection())
        self.targets.load(studio.glyphs)
        self.build_table()
        studio.views.append(self.refresh)
        shell = studio.shell
        shell.connect(shell.tabs.currentChanged, lambda *args: self.show_help())

    # The three areas ---------------------------------------------------------
    def build_inputs(self) -> None:
        self.glyph_input = self.page.add_glyphs(on_current=self.glyph_chosen)
        self.glyph_input.use_selection = lambda: self.use_selection()
        self.glyphs_field = self.glyph_input.field
        self.targets = self.glyph_input.targets
        self.targets.writes.append(self.gate)
        self.selection_button = self.glyph_input.button
        set_help(
            self.glyphs_field,
            "Glyphs",
            "The glyphs to work on. Separate names with spaces, commas or slashes.",
        )
        set_help(
            self.selection_button,
            "Use font selection",
            "Replaces the names here with the Font window selection or the current glyph.",
        )
        self.scope(self.page.inputs)
        self.master_input = self.page.add_masters(
            mode="one or all" if self.WRITES else "one",
            on_current=lambda name: self._master_changed(),
        )
        self.all_masters = self.master_input.all_box

    def scope(self, layout: Any) -> None:
        """Subclass hook: another choice of glyphs, such as "Whole font", under the glyph list."""

    def build_extras(self) -> None:
        extras = self.page.extras
        if self.COMPATIBLE_HELP:
            self.compatible = _check(
                self.widget, extras, COMPATIBLE_LABEL, True, help=self.COMPATIBLE_HELP
            )
        self.allow_bases = _check(
            self.widget, extras, ALLOW_BASES_LABEL, False, help=AUTO_BASES_HELP
        )
        self.allow_bases.setVisible(self.BASES)
        self.allow_hinted = _check(
            self.widget, extras, ALLOW_HINTED_LABEL, False, help=HINTED_HELP
        )
        if self.REMOVE_HINTS:
            self.add_remove_hints(extras)
        extras.addStretch(1)

    def add_remove_hints(self, layout: Any) -> None:
        self.remove_hints_button = _button(
            self.widget,
            layout,
            "Remove PostScript hints",
            self.remove_hints,
            help="Removes PostScript hints immediately from the named glyphs in the chosen masters. Each layer has its own Undo step.",
        )
        self.targets.writes.append(self.remove_hints_button)

    def controls(self) -> None:  # pragma: no cover - overridden
        pass

    def build_table(self) -> None:
        self.table = fontui.glyph_table(list(self.COLUMNS), self.widget)
        self.table.row_selected.connect(self.row_chosen)
        self.layout.addWidget(self.page.embed(self.table), 1)
        if self.TABLE_HELP:
            set_help(self.table.view, "Results", self.TABLE_HELP)

    def line(self) -> Any:
        """A row of settings. ``line.parentWidget()`` shows or hides it as a whole."""
        layout = QtGui.QHBoxLayout(QtGui.QWidget(self.widget))
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(GAP)
        self.layout.addWidget(layout.parentWidget())
        self.lines.append(layout)
        return layout

    # The action bar ----------------------------------------------------------
    def set_operations(self, *operations: Operation, label: str = "Action") -> None:
        """What Preview and Apply do. Two or more get a chooser above the settings."""
        self.operations = operations
        if len(operations) > 1:
            line = self.line()
            self.layout.insertWidget(0, line.parentWidget())
            titles = [operation.label for operation in operations]
            self.operation_box = _combo(self.widget, line, label, titles, help=(
                "Choose what Preview Changes shows and the last button applies."))  # fmt: skip
            self.operation_box.currentIndexChanged.connect(
                lambda *args: self._other_operation()
            )
        self.operation_changed()

    def chosen_operation(self) -> Operation:
        box = getattr(self, "operation_box", None)
        return self.operations[max(0, _index(box)) if box is not None else 0]

    def _other_operation(self) -> None:
        """The table and the ghost show what the action chosen before would do."""
        self.operation_changed()
        self.show_rows([])
        if self.studio.preview is not None:
            self.studio.preview.set_overlay(None)

    def operation_changed(self) -> None:
        chosen = self.chosen_operation()
        for operation in self.operations:
            for control in operation.controls:
                control.setVisible(operation is chosen)
        self.bind_actions(self.widget)

    def bind_actions(self, page: Any) -> None:
        operation = self.chosen_operation()
        self.studio.shell.set_actions(
            page,
            refresh=self.studio.reload,
            preview=lambda: self.guard(lambda: self.preview(operation.planner(), operation.action)),
            apply=lambda: self.guard(lambda: self.run(operation.action, operation.planner())),
            ready=self.gate.isEnabled,
            apply_label=operation.label,
        )  # fmt: skip
        self.show_help()

    def bar_help(self) -> tuple[str, str, str] | None:
        """The help of Preview, and the title and help of Apply; None for a tab that only reads."""
        if not self.operations:
            return None
        operation = self.chosen_operation()
        return (
            f"Shows the proposed {operation.subject} in the table and on the preview glyph. The font stays unchanged.",
            operation.label,
            f"Applies the {operation.subject} to the named glyphs in the chosen masters as one Undo step."
            + (" " + ATTACHED_HELP if self.COMPONENTS else ""),
        )

    def show_help(self) -> None:
        """The bar belongs to all tabs, so the tab in front writes the help of its buttons."""
        shell = self.studio.shell
        if _get(shell.tabs.currentWidget) != self.widget:
            return
        set_help(shell.refresh_button, "Refresh", REFRESH_HELP)
        if texts := self.bar_help():
            preview, title, apply = texts
            set_help(shell.preview_button, "Preview Changes", preview)
            set_help(shell.apply_button, title, apply)

    # Shared state ----------------------------------------------------------
    def names(self) -> list[str]:
        return self.targets.names()

    def every_master(self) -> bool:
        return self.master_input.every()

    def bases_allowed(self) -> bool:
        return bool(self.BASES and _on(self.allow_bases))

    def hinted_allowed(self) -> bool:
        return _on(self.allow_hinted)

    def use_selection(self) -> list[str]:
        names = self.studio.use_selection()
        if not self.targets.load(names):
            return []
        if names:
            self.studio.show_glyph(names[0])
        else:
            self.studio.say(f"{self.app}: Select glyphs in the Font window first.")
        return names

    def refresh(self) -> None:
        """Show the masters and the chosen one, which every tab of the window shares."""
        studio, masters = self.studio, self.master_input
        if (
            self.COMPONENTS
            and not self.every_master()
            and masters.current() != studio.master
        ):
            self.reset_selection()
        if masters.all_names() != list(studio.masters):
            masters.set_masters(studio.masters, studio.master)
        elif studio.master in studio.masters:
            masters.set_current(studio.master)
        if self.table is not None:
            self.table.set_rows(self.records)

    def _master_changed(self) -> None:
        name = self.master_input.current()
        if name and name != self.studio.master and self.targets.valid:
            self.studio.set_glyphs(self.names())
            self.studio.choose_master(name)
            self.studio._refresh()
            self.redraw()

    def glyph_chosen(self, name: str) -> None:
        """A click in the glyph list shows the glyph on the chosen master."""
        self.row_chosen(name)

    def row_chosen(self, name: str, layer: Any = None) -> None:
        if not name:
            return
        if layer and layer != self.studio.master and layer in self.studio.masters:
            self.studio.master = layer
            self.studio._refresh()
        self.studio.show_glyph(name)
        self.redraw()

    def redraw(self) -> None:
        """Draw the previewed change of the shown glyph again; loading a glyph clears it."""
        if self.rows:
            self.studio.ghost(self.rows)

    def selected_components(self) -> bool:
        return self.COMPONENTS

    def reset_selection(self) -> None:
        # A scope change can re-enable the controls, but cannot approve new edits.
        self.enable_moves(True)

    def enable_moves(self, enabled: bool) -> None:
        hints = getattr(self, "remove_hints_button", None)
        for button in self.targets.writes:
            if button is not hints:
                button.setEnabled(enabled and self.targets.valid)

    def show_rows(self, rows: Sequence[Row]) -> None:
        self.rows = list(rows)
        self.records = records(rows)
        self.table.set_rows(self.records)
        if self.COMPONENTS:
            kept = [note for r in rows for *_, note in r.attached]
            attached = bool(kept) and not any(r.has_selection for r in rows)
            self.enable_moves(not attached)
            if attached:
                self.studio.say(_all_kept(kept))

    def preview(self, planner: Planner, action: str = "") -> list[Row]:
        """Plan ``planner`` without writing; fill the table and draw the ghost of the previewed glyph."""
        names = self.names()
        self.studio.set_glyphs(names)
        rows = self.studio.plan(
            planner,
            names,
            all_masters=self.every_master(),
            allow_hinted=self.hinted_allowed(),
            selected_components=self.selected_components(),
            whole_layer=self.WHOLE_LAYER,
        )
        self._preview_action = action
        self._preview_attachments = self.studio.attachments()
        pending = [row for row in rows if row._executable]
        changes = sum(1 for row in pending for change in row.changes if change.edit)
        note = links.preview(
            row.glyph
            for row in pending
            if row.snap
            and row.snap.formulas
            and model.extent_changed(row.snap, simulate(row.snap, row.steps))
        )
        summary = (
            f"{plural(changes, 'proposed change')} across {plural(len(pending), 'layer')}."
            if changes
            else no_change(rows)
        )
        self.studio.say(f"{self.app}: {summary}{_skipped(rows)} {note}".strip())
        self.show_rows(rows)
        if names:
            self.studio.show_glyph(names[0])
        self.studio.ghost(rows)
        return rows

    def run(self, action: str, planner: Planner) -> bool:
        """Write ``planner`` to the chosen glyphs as one labelled step; show the plan."""
        chosen = self.names()
        self.studio.set_glyphs(chosen)
        expected = self._preview_attachments if self._preview_action == action else None
        done = self.studio.apply(action, planner, chosen, all_masters=self.every_master(),
                                 allow_bases=self.bases_allowed(), allow_hinted=self.hinted_allowed(),
                                 selected_components=self.selected_components(),
                                 whole_layer=self.WHOLE_LAYER, preview_attachments=expected)  # fmt: skip
        self.show_rows(self.studio.rows)
        if done:
            self._preview_attachments = None
            self.rows = []  # the outline is written: nothing to draw over it
        if chosen:
            self.studio.show_glyph(chosen[0])
        return done

    def guard(self, action: Callable[[], Any]) -> Any:
        """Run ``action``; a ValueError from a field becomes the status line."""
        try:
            return action()
        except ValueError as error:
            self.studio.say(f"{self.app}: {error}")
            return False

    def remove_hints(self) -> int:
        """The hint opt-in: remove PostScript hints from the chosen layers, one Undo step per layer."""
        names = self.names()
        self.studio.set_glyphs(names)
        return self.studio.remove_hints(names, all_masters=self.every_master())


class TransformTab(Tab):
    """Scriptmix Transform: scale, skew, rotate and move about a chosen origin."""

    WHOLE_LAYER = True

    def controls(self) -> None:
        line = self.line()
        self.scale_x = _dspin(
            self.widget, line, "Scale x %", model.SCALE_RANGE, 100.0, 1
        )
        self.scale_y = _dspin(
            self.widget, line, "Scale y %", model.SCALE_RANGE, 100.0, 1
        )
        self.skew = _dspin(self.widget, line, "Skew °", model.SKEW_RANGE, 0.0)
        line = self.line()
        self.rotate = _dspin(self.widget, line, "Rotate °", model.ROTATE_RANGE, 0.0)
        self.move_x = _dspin(self.widget, line, "Move x", model.MOVE_RANGE, 0.0)
        self.move_y = _dspin(self.widget, line, "Move y", model.MOVE_RANGE, 0.0)
        line = self.line()
        self.origin = _combo(self.widget, line, "Origin", model.ORIGINS, 0)
        self.anchors = _check(self.widget, line, "Move anchors too", True)
        set_help(
            self.scale_x,
            "Scale x",
            "Width as a percentage of the original drawing. The advance stays the same.",
        )
        set_help(
            self.scale_y, "Scale y", "Height as a percentage of the original drawing."
        )
        set_help(
            self.skew,
            "Skew",
            "Horizontal slant in degrees, after scaling. Positive angles lean right.",
        )
        set_help(
            self.rotate,
            "Rotate",
            "Turns the scaled and skewed layer around the origin in degrees. Positive angles turn counterclockwise.",
        )
        set_help(
            self.move_x,
            "Move x",
            "Horizontal shift in font units after rotation. Positive values move right.",
        )
        set_help(
            self.move_y,
            "Move y",
            "Vertical shift in font units after rotation. Positive values move up.",
        )
        set_help(
            self.origin,
            "Origin",
            "The point that stays fixed during scaling, skewing and rotation. Each layer has its own origin.",
        )
        set_help(
            self.anchors,
            "Move anchors too",
            "Applies the same transformation to anchors in each layer.",
        )
        self.set_operations(Operation("transform", self.planner, "transform"))

    def planner(self) -> Planner:
        lin = model.linear(
            _number(self.scale_x),
            _number(self.scale_y),
            _number(self.skew),
            _number(self.rotate),
        )
        choice, move, anchors = (
            _index(self.origin),
            (_number(self.move_x), _number(self.move_y)),
            _on(self.anchors),
        )
        return lambda name, master, snap: model.transform_planner_changes(
            snap, lin, choice, move, anchors
        )


class SlantTab(Tab):
    """Scriptmix Slant (shear about a pivot) and Smart Slant (shear that keeps spacing)."""

    WHOLE_LAYER = True

    def controls(self) -> None:
        line = angle = self.line()
        self.angle = _dspin(
            self.widget, line, "Slant angle °", model.SLANT_RANGE, model.SLANT_DEFAULT
        )
        self.italic = _button(self.widget, line, "Italic angle", self.use_italic)
        line = pivot = self.line()
        self.pivot = _combo(self.widget, line, "Pivot", model.PIVOTS, 1)
        self.anchors = _check(self.widget, line, "Slant anchors too", True)
        line = smart = self.line()
        self.smart_angle = _dspin(
            self.widget,
            line,
            "Slant angle °",
            model.SMART_RANGE,
            model.SLANT_DEFAULT,
        )
        line = spacing = self.line()
        self.sidebearings = _check(
            self.widget, line, "Keep sidebearings (adjust advance)", True
        )
        self.smart_anchors = _check(
            self.widget, line, "Slant anchors too", True
        )
        set_help(
            self.angle,
            "Slant angle",
            "Slants each drawing by this many degrees. Positive angles lean right and the advance stays the same.",
        )
        set_help(
            self.italic,
            "Italic angle",
            "Uses the current master’s italic angle for all chosen masters. Reverses the sign so positive angles lean right.",
        )
        set_help(
            self.pivot,
            "Pivot",
            "Leave points on the baseline or halfway up the master’s x-height in place.",
        )
        set_help(
            self.anchors,
            "Slant anchors too",
            "Moves anchors with the drawing around the chosen pivot.",
        )
        set_help(
            self.smart_angle,
            "Smart slant angle",
            "Slants the drawing in degrees and adjusts its spacing. Positive angles lean right.",
        )
        set_help(
            self.sidebearings,
            "Keep sidebearings",
            "Adjusts the advance to keep both sidebearings. Turn off to keep the advance and the centre of the drawing instead.",
        )
        set_help(
            self.smart_anchors,
            "Slant anchors too",
            "Moves anchors with the drawing, including the spacing adjustment.",
        )
        self.set_operations(
            Operation(
                "slant",
                self.planner,
                "slant",
                (angle.parentWidget(), pivot.parentWidget()),
            ),
            Operation(
                "smart slant",
                self.smart_planner,
                "smart slant",
                (smart.parentWidget(), spacing.parentWidget()),
            ),
        )

    def refresh(self) -> None:
        super().refresh()
        try:
            angle = self.studio.italic_angle()
        except ValueError:
            angle = 0.0
        self.italic.setText(f"Italic angle ({angle:g}°)")
        self.italic.setEnabled(bool(angle))

    def use_italic(self) -> float:
        """Set the slant to the current master's italic angle (FontLab stores it negated)."""
        angle = -self.guard(self.studio.italic_angle)
        self.angle.setValue(angle)
        return angle

    def planner(self) -> Planner:
        angle, half, anchors = (
            _number(self.angle),
            _index(self.pivot) == 1,
            _on(self.anchors),
        )
        model.slant_matrix(angle, 0.0)

        def plan(name: str, master: str, snap: Any) -> Any:
            return model.slant_changes(
                snap,
                angle,
                self.studio.x_height(master) / 2.0 if half else 0.0,
                anchors,
            )

        return plan

    def smart_planner(self) -> Planner:
        angle, sidebearings, anchors = (
            _number(self.smart_angle),
            _on(self.sidebearings),
            _on(self.smart_anchors),
        )
        model.smart_check(angle)
        return lambda name, master, snap: model.smart_changes(
            snap, angle, sidebearings, anchors
        )


class RotateTab(Tab):
    """Scriptmix Rotate Selection and Reflect Selection Horizontally/Vertically."""

    COMPONENTS = True
    BASES = False  # the originals always refused bases of automatic composites

    def controls(self) -> None:
        line = angle = self.line()
        self.angle = _dspin(
            self.widget,
            line,
            "Angle (+ CCW, − CW)",
            model.ROTATE_RANGE,
            model.ROTATE_DEFAULT,
        )
        set_help(
            self.angle,
            "Angle",
            "Rotates selected nodes and components about their shared centre in degrees. Positive angles turn counterclockwise.",
        )
        line = presets = self.line()
        for degrees in model.PRESETS:
            for sign, word in ((1, "CCW"), (-1, "CW")):
                write = _button(
                    self.widget,
                    line,
                    f"{degrees}° {word}",
                    lambda value=sign * degrees: self.preset(value),
                    help=f"Immediately rotates selected nodes and components {degrees}° {'clockwise' if sign < 0 else 'counterclockwise'} about their shared centre. Use Edit > Undo to reverse the rotation. {ATTACHED_HELP}",
                )
                self.targets.writes.append(write)
        self.set_operations(
            Operation(
                "rotation",
                self.planner,
                "rotate",
                (angle.parentWidget(), presets.parentWidget()),
            ),
            *(
                Operation(
                    f"{axis} reflection",
                    lambda axis=axis: self.reflect_planner(axis),
                    f"reflect {axis}",
                )
                for axis in model.REFLECTIONS
            ),
        )

    def preset(self, value: float) -> Any:
        """A preset button sets the angle and applies immediately, as in the original."""
        self.angle.setValue(value)
        self._preview_attachments = None
        return self.guard(lambda: self.run("rotate", self.planner()))

    def planner(self) -> Planner:
        lin = model.rotation_linear(_number(self.angle))
        return lambda name, master, snap: model.selection_plan(snap, lin)

    def reflect_planner(self, axis: str) -> Planner:
        lin = model.REFLECTIONS[axis]
        return lambda name, master, snap: model.selection_plan(snap, lin)


TAB_CLASSES = (
    ("Transform", TransformTab),
    ("Slant", SlantTab),
    ("Rotate & reflect", RotateTab),
)

__all__ = ["TAB_CLASSES", "Gate", "Operation", "RotateTab", "SlantTab", "Tab", "TransformTab", "records"]
