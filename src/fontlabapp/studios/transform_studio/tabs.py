# this_file: src/fontlabapp/studios/transform_studio/tabs.py
# SPDX-License-Identifier: Apache-2.0
"""The three Transform Studio tabs (Transform, Slant, Rotate & reflect) and the shared ``Tab`` base.

What: each tab is a plain Qt widget over the shared ``Studio`` state with the
same glyph row (names field, "Use font selection", preview master, "All
masters", the bases opt-in where the original script offered it) and a
sortable ``GlyphTable`` of the last plan: one row per change, or one row per
skipped layer with its note. Choosing a row shows that glyph in the TGlyph
preview. Every action has a "Preview" button that plans, fills the table and
draws the planned outline as a ghost (``preview.set_overlay``) without writing,
and an apply button that writes one labelled Undo step. Hinted layers are
skipped unless "Edit hinted layers anyway" is ticked or their hints are removed.
Why: one window replaces six Scriptmix ``Scripts/Contours`` tools (Phase D A6).
``Tab`` and the field helpers are reused by ``fontlabapp.studios.align_nudge.tabs``.
"""

from collections.abc import Callable, Sequence
from typing import Any

from PythonQt import QtGui

import fontlabapp.fontui as fontui
from fontlabapp.core import linked_metrics as links
from fontlabapp.core.scripting import ATTACHED_HELP, _all_kept
from fontlabapp.qt.help import set_help

from .._kerning_ui import AUTO_BASES_HELP, HINTED_HELP
from .._kerning_ui import button as _button
from .._kerning_ui import check as _check
from .._kerning_ui import GlyphTargets, combo, line_edit, row
from . import model
from .geometry import plural, simulate
from .session import NO_FONT, Planner, Row, Studio, _skipped, no_change

PLAN_COLUMNS = ("Glyph", "Master", "Item", "Before", "After", "Note")
ALLOW_BASES_LABEL = (
    "Edit base glyphs"  # Scriptmix "Also edit bases of automatic composites", off
)
ALLOW_HINTED_LABEL = "Edit hinted layers anyway"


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


class Tab:
    """A tab bound to the studio: glyph row, master row, the action area and a result table."""

    #: Whether the tab moves whole layers, so composites need ``scripting._composite_note``.
    WHOLE_LAYER = False

    COMPONENTS = False
    COLUMNS: Sequence[str] = PLAN_COLUMNS
    BASES = True  # False where the original script never offered the bases opt-in

    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.app = studio.APP
        self._preview_action = ""
        self._preview_attachments: tuple | None = None
        self.widget = QtGui.QWidget()
        self.layout = QtGui.QVBoxLayout(self.widget)
        self.records: list[tuple[str, str | None, tuple[Any, ...]]] = []
        glyphs = self.line()
        if not studio.views and studio.shell.package() is not None:
            try:
                studio.use_selection()
            except (RuntimeError, ValueError, TimeoutError):
                studio.say("Could not read the selection. Type the glyph names here.")
        self.glyphs_field = row(
            self.widget,
            glyphs,
            "Glyphs",
            line_edit(self.widget, placeholder="Select glyphs or type names"),
            "Enter the glyphs to work on. Separate names with spaces, commas or slashes.",
        )
        self.targets = GlyphTargets(self.glyphs_field, studio.say)
        _button(
            self.widget,
            glyphs,
            "Use font selection",
            self.use_selection,
            help="Replaces the names here with the Font window selection or the current glyph.",
        )
        masters = self.line()
        self.master_box = _combo(
            self.widget,
            masters,
            "Preview master",
            [],
            help="Shows this master in the preview. The tab works on this master unless All masters is on.",
        )
        self.master_box.currentIndexChanged.connect(
            lambda *args: self._master_changed()
        )
        self.all_masters = _check(
            self.widget,
            masters,
            "All masters",
            False,
            help="Works on the named glyphs in every master of this font.",
        )
        self.allow_bases = _check(
            self.widget,
            masters,
            ALLOW_BASES_LABEL,
            False,
            help=AUTO_BASES_HELP,
        )
        self.allow_bases.setVisible(self.BASES)
        self.write_note = QtGui.QLabel("", self.widget)
        self.write_note.setWordWrap(True)
        self.layout.addWidget(self.write_note)
        self.controls()
        hints = self.line()
        self.hint_note = QtGui.QLabel("Hinted layers are skipped.", self.widget)
        self.hint_note.setWordWrap(True)
        hints.addWidget(self.hint_note, 1)
        self.allow_hinted = _check(
            self.widget,
            hints,
            ALLOW_HINTED_LABEL,
            False,
            help=HINTED_HELP,
        )
        self.remove_hints_button = _button(
            self.widget,
            hints,
            "Remove PostScript hints",
            self.remove_hints,
            help="Removes PostScript hints immediately from the named glyphs in the chosen masters. Each layer has its own Undo step.",
        )
        if self.COMPONENTS:
            for signal in (
                self.glyphs_field.textChanged,
                self.all_masters.toggled,
            ):
                signal.connect(lambda *args: self.reset_selection())
        self.targets.writes.append(self.remove_hints_button)
        self.targets.load(studio.glyphs)
        self.table = fontui.glyph_table(list(self.COLUMNS), self.widget)
        self.table.row_selected.connect(self.row_chosen)
        self.layout.addWidget(studio.shell.embed(self.table), 1)
        studio.views.append(self.refresh)

    def controls(self) -> None:  # pragma: no cover - overridden
        pass

    def line(self) -> Any:
        layout = QtGui.QHBoxLayout()
        self.layout.addLayout(layout)
        return layout

    # Shared state ----------------------------------------------------------
    def names(self) -> list[str]:
        return self.targets.names()

    def every_master(self) -> bool:
        return _on(self.all_masters)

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
        studio = self.studio
        if (
            self.COMPONENTS
            and not self.every_master()
            and _get(self.master_box.currentText) != studio.master
        ):
            self.reset_selection()
        self.master_box.blockSignals(True)
        self.master_box.clear()
        self.master_box.addItems(list(studio.masters))
        if studio.master in studio.masters:
            self.master_box.setCurrentIndex(studio.masters.index(studio.master))
        self.master_box.blockSignals(False)
        if not studio.master:
            self.write_note.setText(NO_FONT)
        else:
            self.write_note.setText(
                f"Only {studio.master} changes unless All masters is on."
            )
        self.table.set_rows(self.records)

    def _master_changed(self) -> None:
        name = _get(self.master_box.currentText)
        if name and name != self.studio.master and self.targets.valid:
            self.studio.set_glyphs(self.names())
            self.studio.choose_master(name)
            self.studio._refresh()

    def row_chosen(self, name: str, layer: Any = None) -> None:
        if not name:
            return
        if layer and layer != self.studio.master and layer in self.studio.masters:
            self.studio.master = layer
            self.studio._refresh()
        self.studio.show_glyph(name)

    def selected_components(self) -> bool:
        return self.COMPONENTS

    def reset_selection(self) -> None:
        # A scope change can re-enable the controls, but cannot approve new edits.
        self.enable_moves(True)

    def enable_moves(self, enabled: bool) -> None:
        for button in self.targets.writes:
            if button is not self.remove_hints_button:
                button.setEnabled(enabled and self.targets.valid)

    def show_rows(self, rows: Sequence[Row]) -> None:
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
        if done:
            self._preview_attachments = None
        self.show_rows(self.studio.rows)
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

    def pair(
        self, layout: Any, subject: str, planner: Callable[[], Planner], action: str
    ) -> None:
        """A "Preview …" and an apply button for one planner."""
        _button(
            self.widget,
            layout,
            f"Preview {subject}",
            lambda: self.guard(lambda: self.preview(planner(), action)),
            help=f"Shows the proposed {subject} in the table and on the preview glyph. The font stays unchanged.",
        )
        write = _button(
            self.widget,
            layout,
            action[0].upper() + action[1:],
            lambda: self.guard(lambda: self.run(action, planner())),
            help=f"Applies the {subject} to the named glyphs in the chosen masters as one Undo step."
            + (" " + ATTACHED_HELP if self.COMPONENTS else ""),
        )
        self.targets.writes.append(write)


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
        self.rotate = _dspin(self.widget, line, "Rotate °", model.ROTATE_RANGE, 0.0)
        line = self.line()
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
        self.pair(self.line(), "transform", self.planner, "transform")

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
        line = self.line()
        self.angle = _dspin(
            self.widget, line, "Slant angle °", model.SLANT_RANGE, model.SLANT_DEFAULT
        )
        self.italic = _button(self.widget, line, "Italic angle", self.use_italic)
        line = self.line()
        self.pivot = _combo(self.widget, line, "Pivot", model.PIVOTS, 1)
        self.anchors = _check(self.widget, line, "Slant anchors too", True)
        self.pair(self.line(), "slant", self.planner, "slant")
        line = self.line()
        self.smart_angle = _dspin(
            self.widget,
            line,
            "Smart slant angle °",
            model.SMART_RANGE,
            model.SLANT_DEFAULT,
        )
        line = self.line()
        self.sidebearings = _check(
            self.widget, line, "Keep sidebearings (adjust advance)", True
        )
        self.smart_anchors = _check(
            self.widget, line, "Slant anchors too (smart)", True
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
        self.pair(self.line(), "smart slant", self.smart_planner, "smart slant")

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
        line = self.line()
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
        self.pair(line, "rotation", self.planner, "rotate")
        line = self.line()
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
        for axis in model.REFLECTIONS:
            self.pair(
                self.line(),
                f"{axis} reflection",
                lambda axis=axis: self.reflect_planner(axis),
                f"reflect {axis}",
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

__all__ = ["TAB_CLASSES", "RotateTab", "SlantTab", "Tab", "TransformTab", "records"]
