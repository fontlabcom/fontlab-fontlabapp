# this_file: src/fontlabapp/studios/anchor_studio/tabs.py
# SPDX-License-Identifier: Apache-2.0
"""The five Anchor Studio tabs: Place, Align, Rename & delete, Clean-up and Overlays.

What: each tab is a plain Qt widget over the shared ``Studio`` state with the
same glyph row (names field, "Use font selection", preview master and "All
masters") and a sortable ``GlyphTable`` of the last plan or reading: one row
per anchor change, or one row per skipped layer with its note. Choosing a row
shows that glyph in the TGlyph preview (contract §1.8). Every writing action
has a "Preview" button that plans without writing and an apply button that
writes one labelled Undo step. The Overlays tab only reads.
Why: one window replaces the eleven Scriptmix ``Scripts/Anchors`` tools (Phase D A3).
Used by ``fontlabapp.studios.anchor_studio`` (tab builders and ``show``).
"""

from collections.abc import Callable, Sequence
from typing import Any

from PythonQt import QtCore, QtGui

import fontlabapp.fontui as fontui
from fontlabapp.qt.help import set_help
from fontlabapp.ui import FlyPage

from .._kerning import ERRORS
from .._kerning_ui import AUTO_BASES_HELP, button, check, combo, line_edit, note, row, spin
from .._kerning_ui import get as _get
from .._tool_page import MasterList
from . import APP, model
from .session import NO_FONT, Row, Studio

ANCHOR_COLUMNS = ("Glyph", "Master", "Anchor", "x", "y")
PLAN_COLUMNS = ("Glyph", "Master", "Anchor", "Before", "After", "Note")
LISTED_GLYPHS = (
    300  # limit the opening tables like Spacing Studio, never the glyph fields
)
SCOPES = ("Glyph list", "Whole font")
OFFSET_RANGE = (-1000, 1000)
ANGLE_RANGE = (-45, 45)
STEP_RANGE = (1, 500)
STEP_DEFAULT = 10
FRACTION_DEFAULT = 50
SNAP_METRIC_DEFAULT = 1  # x-height
CLOUD_DEFAULT = "top"
CENTRE_DEFAULT = "top, bottom"


def _count(number: int, name: str) -> str:
    return f"{number} {name}{'s' if number != 1 else ''}"


def _text(field: Any) -> str:
    return str(_get(field.text)).strip()


def _value(spin: Any) -> int:
    return int(_get(spin.value))


def _number(spin: Any) -> float:
    return float(_get(spin.value))


def _on(box: Any) -> bool:
    return bool(_get(box.isChecked))


def records(rows: Sequence[Row]) -> list[tuple[str, str, tuple[str, ...]]]:
    """Table rows: one per anchor change, or one per layer without changes."""
    out = []
    for row in rows:
        if not row.changes:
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

    COLUMNS: Sequence[str] = PLAN_COLUMNS
    CLEANUP = False
    WRITES = True  # writing tabs show the bases opt-in and the hint remover

    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.helps: dict[str, str] = {}
        self.page = FlyPage(None, say=studio.say)
        self.widget, self.layout = self.page.widget, self.page.process
        self.records: list[tuple[str, str | None, tuple[Any, ...]]] = []
        self.accepted: tuple[Row, ...] | None = None
        self.accepted_action: str | None = None
        self.must_preview = False
        #: One per operation: (name, preview button, write button).
        self.operations: list[tuple[str, Any, Any]] = []
        self.blocks: list[Any] = []
        self.chooser: Any = None
        self.more: list[Any] = []
        owner = self.widget
        glyphs = self.page.add_glyphs(on_current=studio.show_glyph)
        glyphs.use_selection = self.use_selection  # the tab also reads anchors
        self.glyphs_field, self.targets = glyphs.field, glyphs.targets
        set_help(
            self.glyphs_field,
            "Glyphs",
            "Type glyph names separated by spaces, commas or slashes. "
            "Whole font overrides this list for renaming, deletion and clean-up.",
        )
        set_help(
            glyphs.button,
            "Use font selection",
            "Replaces this list with the Font window selection or the current glyph. "
            "The preview shows the first glyph.",
        )
        self.master_box = MasterList(
            owner,
            title="Master",
            on_current=lambda name: self._master_changed(),
        )
        self.page.inputs.addWidget(self.page.embed(self.master_box))
        set_help(
            self.master_box.view,
            "Master",
            "Shows this master in the preview on every tab. "
            "Clean-up always uses every master and optical alignment uses only this one.",
        )
        self.all_masters = self.master_box.all_box
        set_help(
            self.all_masters,
            "All masters",
            "Remove hints from the listed glyphs in every master. Clean-up itself always uses every master."
            if self.CLEANUP
            else "Include every master of each glyph in this tab’s actions. Optical alignment always uses the preview master.",
        )
        self.all_masters.setVisible(self.WRITES)
        self.write_note = note(owner, self.page.inputs)
        self.allow_bases = None
        if self.WRITES:
            extras = self.page.extras
            if self.CLEANUP:
                extras.addWidget(self.all_masters)  # it only affects the hint remover
            self.allow_bases = check(
                owner,
                extras,
                "Edit bases of auto glyphs",
                False,
                help=AUTO_BASES_HELP,
            )
            remove = button(
                owner,
                extras,
                "Remove PostScript hints",
                self.remove_hints,
                "Hinted layers are skipped. Removes PostScript hints from the listed glyphs in the "
                "chosen masters, even when Whole font is selected. Each layer has its own Undo step.",
            )
            self.targets.writes.append(remove)
            extras.addStretch(1)
        self.controls()
        if self.chooser is not None:
            self.chooser.currentIndexChanged.connect(lambda *args: self.choose())
            self.choose()
        self.table = fontui.glyph_table(list(self.COLUMNS), owner)
        set_help(
            self.table.view,
            "Anchor changes" if self.WRITES else "Overlay positions",
            "Shows anchor positions in font units, changes and skipped layers. "
            "Select a row to preview its glyph and master."
            if self.WRITES
            else "Lists anchor positions in font units from Show cloud or Show rings. "
            "Select a row to preview its glyph and master.",
        )
        self.table.row_selected.connect(self.row_chosen)
        self.layout.addWidget(self.page.embed(self.table), 1)
        self.glyphs_field.textChanged.connect(lambda *args: self._glyphs_changed())
        studio.views.append(self.refresh)
        self.bind()

    # Operations and the action bar --------------------------------------------
    def operation_box(self, help: str) -> None:
        """A combo at the top of the settings; ``block`` adds one set of settings per item."""
        line = QtGui.QHBoxLayout()
        self.chooser = row(self.widget, line, "Action", combo(self.widget, []), help)
        line.addStretch(1)
        self.layout.addLayout(line)

    def block(self, name: str) -> Any:
        """The layout for the settings of operation ``name``."""
        box = QtGui.QWidget(self.widget)
        layout = QtGui.QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        self.layout.addWidget(box)
        self.blocks.append(box)
        if self.chooser is not None:
            self.chooser.addItem(name)
        return layout

    def operation_index(self) -> int:
        return max(_get(self.chooser.currentIndex), 0) if self.chooser is not None else 0

    def choose(self) -> None:
        for index, box in enumerate(self.blocks):
            box.setVisible(index == self.operation_index())
        if getattr(self, "table", None) is not None:  # not during construction
            self.bind()

    def current_operation(self) -> tuple[str, Any, Any]:
        return self.operations[self.operation_index()]

    def bind(self) -> None:
        """Put the chosen operation's Preview and write buttons in the action bar."""
        _, _, write = self.current_operation()
        hidden = [b for op in self.operations for b in op[1:]]
        self.studio.shell.set_actions(
            self.widget,
            refresh=self.studio.reload,
            preview=lambda: self.current_operation()[1].click(),
            apply=lambda: self.current_operation()[2].click(),
            ready=lambda: bool(self.studio.master)
            and bool(_get(self.current_operation()[2].isEnabled)),
            apply_label=_get(write.text),
            replaces=hidden,
            more=self.more,
            primary="apply",
        )
        self.action_help()

    def action_help(self) -> None:
        """F1 text of the shared Preview and Apply buttons, while this tab is shown."""
        shell = self.studio.shell
        if _get(shell.tabs.currentWidget) != self.widget:
            return
        _, preview, write = self.current_operation()
        for target, source in ((shell.preview_button, preview), (shell.apply_button, write)):
            set_help(target, _get(source.text), self.helps[_get(source.text)])

    def controls(self) -> None:  # pragma: no cover - overridden
        pass

    def settle(self) -> None:
        """Finish work that waits for a pause in typing (the Rename tab has some)."""

    # Shared state ----------------------------------------------------------
    def names(self) -> list[str]:
        return self.targets.names()

    def every_master(self) -> bool:
        return bool(self.WRITES and _on(self.all_masters))

    def bases_allowed(self) -> bool:
        return bool(self.WRITES and _on(self.allow_bases))

    def use_selection(self) -> list[str]:
        names = self.studio.use_selection()
        if not self.targets.load(names):
            return []
        if names:
            self.studio.show_glyph(names[0])
            self.read_current(names)
            if len(names) <= LISTED_GLYPHS:
                self.studio.say(f"Selected {_count(len(names), 'glyph')}.")
            else:
                self.studio.say(
                    f"Showing the first {LISTED_GLYPHS} glyphs. Actions use all {len(names)}."
                )
        else:
            self.studio.say(f"{APP}: Select glyphs in the Font window first.")
        return names

    def _glyphs_changed(self) -> None:
        self.show_current([])
        self._master_note()
        self.studio.shell.update_actions()

    def _master_note(self) -> None:
        self.write_note.setText("" if self.studio.master else NO_FONT)

    def read_current(self, names: list[str]) -> None:
        """A missing glyph on another tab must not overwrite the result of an edit."""
        try:
            self.show_current(
                self.studio.anchor_rows(
                    names[:LISTED_GLYPHS], all_masters=not self.WRITES
                )
            )
        except ERRORS as error:
            self.show_current([])
            self.write_note.setText(str(error))

    def show_current(
        self, anchors: Sequence[tuple[str, str, str, float, float]]
    ) -> None:
        """Show the current positions only until a preview replaces them."""
        if self.accepted is not None:
            self.must_preview = True
        self.accepted = None
        self.accepted_action = None
        self.records = []
        self.table.set_rows(
            [
                (glyph, master, (master, name, model.point_text(x, y), "", ""))
                for glyph, master, name, x, y in anchors
                if master == self.studio.master
            ]
        )

    def refresh(self) -> None:
        studio = self.studio
        box = self.master_box
        # Never refill from a click in the list: only a changed font does that.
        if box.all_names() != list(studio.masters):
            blocked = box.view.blockSignals(True)  # or each new row counts the anchors
            box.set_masters(studio.masters, studio.master)
            box.view.blockSignals(blocked)
        elif studio.master in studio.masters and box.current() != studio.master:
            blocked = box.view.blockSignals(True)
            box.setCurrentIndex(studio.masters.index(studio.master))
            box.view.blockSignals(blocked)
        self._master_note()
        if self.WRITES and studio.master and not self.records and self.targets.valid and self.names():
            self.read_current(self.names())
        else:
            self.table.set_rows(self.records)

    def _master_changed(self) -> None:
        name = self.master_box.current()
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

    def show_rows(self, rows: Sequence[Row]) -> None:
        self.records = records(rows)
        self.table.set_rows(self.records)

    def chosen(self) -> list[str]:
        """The glyphs an action reads or writes (tabs with a scope widen it)."""
        return self.names()

    def preview(
        self,
        planner: model.Planner,
        *,
        masters: Sequence[str] | None = None,
        action: str | None = None,
    ) -> list[Row]:
        """Plan ``planner`` without writing; the table shows every change and skip."""
        names = self.chosen()
        self.studio.set_glyphs(names)
        rows = self.studio.plan(
            planner, names, all_masters=self.every_master(), masters=masters
        )
        self.show_rows(rows)
        self.accepted = tuple(rows)
        self.accepted_action = action
        self.must_preview = False
        changes = sum(len(row.edits) for row in rows)
        self.studio.say(
            f"Preview only. Checked {_count(len(rows), 'layer')} and found {_count(changes, 'anchor change')}."
        )
        if names:
            self.studio.show_glyph(names[0])
        return rows

    def run(
        self,
        action: str,
        planner: model.Planner,
        *,
        masters: Sequence[str] | None = None,
    ) -> bool:
        """Write ``planner`` to the chosen glyphs as one labelled step; show the plan."""
        if _text(self.table.filter_box):
            self.studio.say("Clear the table filter before applying changes.")
            return False
        if self.must_preview:
            self.studio.say(
                "The font or controls changed since Preview. Preview again."
            )
            return False
        if self.accepted is not None and self.accepted_action != action:
            self.studio.say("Preview this action before applying changes.")
            return False
        chosen = self.chosen()
        self.studio.set_glyphs(chosen)
        checked = None
        if self.accepted is not None:
            current = self.studio.plan(
                planner,
                chosen,
                all_masters=self.every_master(),
                masters=masters,
            )
            if tuple(current) != self.accepted:
                self.accepted = None
                self.accepted_action = None
                self.must_preview = True
                self.show_rows(current)
                self.studio.say(
                    "The font or controls changed since Preview. Preview again."
                )
                return False
            checked = current
        done = self.studio.apply(action, planner, chosen, all_masters=self.every_master(), masters=masters,
                                 allow_bases=self.bases_allowed(), checked=checked)  # fmt: skip
        self.accepted = None
        self.accepted_action = None
        self.must_preview = False
        self.show_rows(self.studio.rows)
        if chosen:
            self.studio.show_glyph(chosen[0])
        return done

    def guard(self, action: Callable[[], Any]) -> Any:
        """Run ``action``; a ValueError from a field becomes the status line."""
        try:
            return action()
        except ValueError as error:
            self.studio.say(f"{APP}: {error}")
            return False

    def remove_hints(self) -> int:
        """The hint opt-in: remove PostScript hints from the chosen layers, one Undo step per layer."""
        if _text(self.table.filter_box):
            self.studio.say("Clear the table filter before removing hints.")
            return 0
        names = self.names()
        self.studio.set_glyphs(names)
        return self.studio.remove_hints(names, all_masters=self.every_master())

    def pair(
        self,
        layout: Any,
        subject: str,
        planner: Callable[[], model.Planner],
        action: str,
        preview_help: str,
        apply_help: str,
        *,
        caption: str = "",
        masters: Callable[[], Sequence[str] | None] = lambda: None,
    ) -> Any:
        """One operation: its Preview and write buttons. The action bar runs them.

        The write button keeps the original Undo label even with a shorter name.
        """
        help_preview = preview_help + " The font stays unchanged."
        help_write = (apply_help + " Skips hinted and automatic layers. The edit takes one Undo step. "
                      "Undo cannot restore anchors or locks on rebuilt automatic glyphs.")  # fmt: skip
        preview = button(
            self.widget,
            layout,
            f"Preview {subject}",
            lambda: self.guard(
                lambda: self.preview(planner(), masters=masters(), action=action)
            ),
            help_preview,
        )
        write = button(
            self.widget,
            layout,
            caption or action.capitalize(),
            lambda: self.guard(lambda: self.run(action, planner(), masters=masters())),
            help_write,
        )
        self.targets.writes.append(write)
        self.helps[f"Preview {subject}"] = help_preview
        self.helps[caption or action.capitalize()] = help_write
        self.operations.append((subject, preview, write))
        return write


class PlaceTab(Tab):
    """Place From Bounds: add or move top/bottom/_top/_bottom from the ink box."""

    def controls(self) -> None:
        self.anchor_rows = []
        for name, edge, on in model.BOUNDS_ANCHORS:
            line = QtGui.QHBoxLayout()
            tick = check(
                self.widget,
                line,
                f"{name} at the {edge} edge",
                on,
                help=f"Add or move {name} to the horizontal centre of each glyph’s "
                f"ink box at the {edge} edge. Empty layers are skipped.",
            )
            offset = row(
                self.widget,
                line,
                "Offset",
                spin(self.widget, *OFFSET_RANGE, 0),
                f"Distance of {name} from the {edge} edge in font units. "
                "Positive values move it outwards and negative values inwards.",
            )
            self.anchor_rows.append((name, edge, tick, offset))
            self.layout.addLayout(line)
        line = QtGui.QHBoxLayout()
        self.pair(
            line,
            "placement",
            self.planner,
            "place anchors",
            "Lists the positions the ticked anchors would get in each chosen layer.",
            "Adds or moves the ticked anchors on the listed glyphs in the chosen masters.",
        )
        self.layout.addLayout(line)

    def wanted(self) -> list[tuple[str, str, float]]:
        return [
            (name, edge, float(_value(offset)))
            for name, edge, tick, offset in self.anchor_rows
            if _on(tick)
        ]

    def planner(self) -> model.Planner:
        return self.studio.bounds_planner(self.wanted())


class AlignTab(Tab):
    """Center Horizontally, Snap To Metrics, Round To Grid and Optical Center."""

    def controls(self) -> None:
        owner = self.widget
        self.operation_box(
            "Choose what to do with the anchors: centre them, snap them to a metric, "
            "round them to a grid or centre the top anchor optically."
        )
        box = self.block("Centre")
        centre = QtGui.QHBoxLayout()
        self.centre_names = row(
            owner,
            centre,
            "Centre",
            line_edit(owner, CENTRE_DEFAULT, "top, bottom"),
            "Names of existing anchors to move horizontally, separated by commas or semicolons. Spaces inside names are kept.",
        )
        self.reference = row(
            owner,
            centre,
            "Across",
            combo(owner, [label for label, _ in model.REFERENCES]),
            "Measure across the advance width or the bounding box of the ink. "
            "The italic angle pivots at the baseline for width and halfway up the box for ink.",
        )
        self.fraction = QtGui.QSlider(owner)
        self.fraction.setOrientation(QtCore.Qt.Horizontal)
        self.fraction.setRange(0, 100)
        self.fraction.setValue(FRACTION_DEFAULT)
        row(
            owner,
            centre,
            "Position %",
            self.fraction,
            "Set the horizontal position from 0% at the left edge to 100% at the right. "
            "Use 50% to centre the anchors.",
        )
        box.addLayout(centre)
        slant = QtGui.QHBoxLayout()
        angle = QtGui.QDoubleSpinBox(owner)
        angle.setRange(*ANGLE_RANGE)
        angle.setDecimals(1)
        angle.setSuffix("°")
        try:
            angle.setValue(self.studio.italic_angle())
        except ValueError:
            pass
        self.angle = row(
            owner,
            slant,
            "Italic angle",
            angle,
            "Slant the reference line by this many degrees. Negative values lean right.",
        )
        button(
            owner,
            slant,
            "Use font angle",
            self.use_italic_angle,
            "Fills in the font’s italic angle to one decimal place.",
        )
        self.pair(
            slant,
            "centring",
            self.centre_planner,
            "centre anchors",
            "Shows where the named anchors would move horizontally on the listed glyphs.",
            "Moves the named anchors sideways on the listed glyphs in the chosen masters.",
        )
        self.angle_warning = note(owner, slant)
        set_help(
            self.angle_warning,
            "Italic angle scope",
            "Warns when one italic angle is being used for several masters.",
        )
        self.all_masters.toggled.connect(lambda *args: self._angle_note())
        slant.addStretch(1)
        box.addLayout(slant)
        box = self.block("Snap to metric")
        snap = QtGui.QHBoxLayout()
        self.snap_names = row(
            owner,
            snap,
            "Snap",
            line_edit(owner, CLOUD_DEFAULT, "top"),
            "Names of existing anchors to move vertically, separated by commas or semicolons. Spaces inside names are kept.",
        )
        self.metric = row(
            owner,
            snap,
            "Metric",
            combo(owner, [label for label, _ in model.METRICS]),
            "Use this height from each chosen master. The baseline is zero.",
        )
        self.metric.setCurrentIndex(SNAP_METRIC_DEFAULT)
        self.snap_offset = row(
            owner,
            snap,
            "Offset",
            spin(owner, *OFFSET_RANGE, 0),
            "Distance from the metric in font units. Positive moves up and negative moves down.",
        )
        box.addLayout(snap)
        snap_actions = QtGui.QHBoxLayout()
        self.snap_values = note(owner, snap_actions)
        set_help(
            self.snap_values,
            "Metric heights",
            "Shows the target metric height for each chosen master.",
        )
        self.pair(
            snap_actions,
            "snapping",
            self.snap_planner,
            "snap anchors",
            "Shows the new heights for the named anchors in each chosen master.",
            "Moves the named anchors on the listed glyphs to each master’s metric plus the offset, keeping x.",
        )
        box.addLayout(snap_actions)
        box = self.block("Round to grid")
        grid = QtGui.QHBoxLayout()
        self.round_names = row(
            owner,
            grid,
            "Round",
            line_edit(owner, placeholder="all anchors"),
            "Type anchor names separated by commas or semicolons. Spaces inside names are kept. Leave blank to round every anchor.",
        )
        self.step = row(
            owner,
            grid,
            "Grid step",
            spin(owner, *STEP_RANGE, STEP_DEFAULT),
            "Rounds to the nearest multiple of this many font units. Half steps round up.",
        )
        self.do_x = check(
            owner, grid, "Round x", True, help="Round horizontal positions to the grid."
        )
        self.do_y = check(
            owner, grid, "Round y", True, help="Round vertical positions to the grid."
        )
        box.addLayout(grid)
        rounding = QtGui.QHBoxLayout()
        self.pair(
            rounding,
            "rounding",
            self.round_planner,
            "round anchors",
            "Shows the anchor coordinates that would change on the listed glyphs.",
            "Rounds the ticked coordinates to the grid on the listed glyphs in the chosen masters.",
        )
        box.addLayout(rounding)
        box = self.block("Optical centre")
        optical = QtGui.QHBoxLayout()
        optical.addWidget(QtGui.QLabel("Moves top anchors in the shown master only.", owner))
        self.pair(
            optical,
            "optical centre",
            self.studio.optical_planner,
            "align top optically",
            "Shows the optical centre estimated from the ink of each listed glyph in the preview master.",
            "Moves each existing top anchor sideways to the optical centre in the preview master only.",
            masters=lambda: [self.studio.master] if self.studio.master else None,
        )
        box.addLayout(optical)

    def use_italic_angle(self) -> float:
        angle = self.guard(self.studio.italic_angle)
        if angle is not False:
            self.angle.setValue(float(angle))
        return angle

    def _angle_note(self) -> None:
        self.angle_warning.setText(
            "One angle is used for every chosen master; other masters may have another angle."
            if self.every_master() and len(self.studio.masters) > 1
            else ""
        )

    def centre_planner(self) -> model.Planner:
        self._angle_note()
        reference = model.REFERENCES[_get(self.reference.currentIndex)][1]
        fraction = _value(self.fraction) / 100
        return self.studio.centre_planner(model.parse_names(_text(self.centre_names)), reference, fraction,
                                          _number(self.angle))  # fmt: skip

    def snap_planner(self) -> model.Planner:
        attribute = model.METRICS[_get(self.metric.currentIndex)][1]
        offset = float(_value(self.snap_offset))
        heights = {
            master: self.studio.metric(master, attribute) + offset
            for master in self.studio.targets(self.every_master())
        }
        label = model.METRICS[_get(self.metric.currentIndex)][0]
        self.snap_values.setText(
            f"{label}: "
            + ", ".join(
                f"{master} {model.fmt(value)}" for master, value in heights.items()
            )
        )
        return self.studio.snap_planner(model.parse_names(_text(self.snap_names)), attribute,
                                        offset)  # fmt: skip

    def round_planner(self) -> model.Planner:
        return self.studio.round_planner(_value(self.step), _on(self.do_x), _on(self.do_y),
                                         model.parse_names(_text(self.round_names)))  # fmt: skip


class RenameTab(Tab):
    """Rename Bulk and Delete By Name over the glyph list or the whole font."""

    def controls(self) -> None:
        owner = self.widget
        self.operation_box("Rename anchors, or list their names and delete the ticked ones.")
        box = self.block("Rename")
        rename = QtGui.QHBoxLayout()
        self.find = row(
            owner,
            rename,
            "Find",
            line_edit(owner, placeholder="top"),
            "Finds this text anywhere in an anchor name. Uppercase and lowercase are different.",
        )
        self.replace = row(
            owner,
            rename,
            "Replace with",
            line_edit(owner, placeholder="top.alt"),
            "Replaces each match in the name. An empty or conflicting name stops the entire rename.",
        )
        self.regex = check(
            owner,
            rename,
            "Regular expression",
            False,
            help="Treat Find as a pattern. For example, ^top$ matches only the full name top.",
        )
        box.addLayout(rename)
        actions = QtGui.QHBoxLayout()
        self.scope = row(
            owner,
            self.page.inputs,
            "Scope",
            combo(owner, SCOPES),
            "List, rename or delete anchors in the listed glyphs or the whole font.",
        )
        self.rename_button = self.pair(
            actions,
            "renaming",
            self.rename_planner,
            "rename anchors",
            "Lists proposed names and conflicts in the chosen glyphs and masters.",
            "Renames matching anchors in the chosen glyphs and masters, keeping their positions.",
        )
        box.addLayout(actions)
        box = self.block("Delete")
        delete = QtGui.QHBoxLayout()
        button(
            owner,
            delete,
            "List anchor names",
            self.list_names,
            "Counts layers with each anchor name in the chosen glyphs and masters. Changing the glyphs or masters clears the ticks.",
        )
        self.pair(
            delete,
            "deletion",
            self.delete_planner,
            "delete anchors",
            "Lists the anchors with ticked names that would be removed from the chosen layers.",
            "Deletes every anchor with a ticked name in the chosen glyphs and masters.",
        )
        box.addLayout(delete)
        self.census_scope: tuple | None = None
        self.census_layers: dict[str, set[tuple[str, str, int]]] = {}
        self.census_list = QtGui.QListWidget(owner)
        self.census_list.setAccessibleName("Anchor names")
        set_help(
            self.census_list,
            "Anchor names",
            "Tick the names to delete. Counts show layers with that name, with automatic layers counted separately.",
        )
        self.census_list.hide()
        box.addWidget(self.census_list, 1)
        self.timer = QtCore.QTimer(owner)
        self.timer.setSingleShot(True)
        self.timer.setInterval(250)
        self.studio.shell.connect(self.timer.timeout, self.live_rename)
        self.census_timer = QtCore.QTimer(owner)
        self.census_timer.setSingleShot(True)
        self.census_timer.setInterval(250)
        self.studio.shell.connect(self.census_timer.timeout, self._count_names)
        for signal in (self.find.textChanged, self.replace.textChanged):
            signal.connect(lambda *args: self.live_rename(typing=True))
        for signal in (self.regex.toggled, self.allow_bases.toggled):
            signal.connect(lambda *args: self.live_rename())
        for signal in (self.all_masters.toggled, self.master_box.view.currentTextChanged):
            signal.connect(lambda *args: self.recount())
        self.scope.currentIndexChanged.connect(lambda *args: self._scope_changed())

    def _glyphs_changed(self) -> None:
        if _get(self.scope.currentIndex) == 0:
            super()._glyphs_changed()
            self._clear_census()
            self.census_timer.start()

    def settle(self) -> None:
        """Count the anchors of a glyph list typed in the last moment, before an action."""
        if self.census_timer.isActive():
            self._count_names()

    def guard(self, action: Callable[[], Any]) -> Any:
        self.settle()
        return super().guard(action)

    def remove_hints(self) -> int:
        self.settle()
        return super().remove_hints()

    def use_selection(self) -> list[str]:
        names = super().use_selection()
        status = self.studio.status
        self.settle()
        self.studio.say(status)
        return names

    def _scope_changed(self) -> None:
        renaming = self.accepted_action == "rename anchors" or self.timer.isActive()
        self.recount()
        if renaming:
            self.live_rename()

    def live_rename(self, *, typing: bool = False) -> None:
        """Keep rename conflicts visible without replacing a deletion preview."""
        if self.accepted_action == "delete anchors" or not self.targets.valid:
            return
        self.timer.stop()
        self.rename_button.setEnabled(False)
        self.studio.shell.update_actions()
        self.show_current([])
        whole = _get(self.scope.currentIndex) == 1
        if not whole and not self.names():
            return
        if typing:
            self.timer.start()
        else:
            self.guard(
                lambda: self.preview(self.rename_planner(), action="rename anchors")
            )

    def preview(
        self,
        planner: model.Planner,
        *,
        masters: Sequence[str] | None = None,
        action: str | None = None,
    ) -> list[Row]:
        import fontlabapp.core.history.glyphs as history

        self.timer.stop()
        rows = super().preview(planner, masters=masters, action=action)
        if action != "rename anchors":
            return rows
        self.rename_button.setEnabled(False)
        pending = dict.fromkeys(
            r.glyph for r in rows if r.edits and not r.note and not r.blocked
        )
        if not pending:
            return rows
        # Even a short glyph list needs a whole-font scan for automatic users.
        try:
            facts = history.scan_auto_facts(self.studio.package())
        except ERRORS as error:
            raise ValueError(str(error)) from error
        blocked = history.refusals(
            facts,
            pending,
            "geometry",
            allow_bases=self.bases_allowed(),
        )
        if blocked:
            self.records[:0] = [
                (name, None, ("", "blocked", "", "", reason))
                for name, reason in blocked.items()
            ]
            self.table.set_rows(self.records)
            name, reason = next(iter(blocked.items()))
            self.studio.say(f"Cannot rename anchors in {name}: {reason}.")
        elif not any(r.blocked for r in rows):
            self.rename_button.setEnabled(self.targets.valid)
        self.studio.shell.update_actions()
        return rows

    def _scope(self) -> tuple:
        whole = _get(self.scope.currentIndex) == 1
        names = self.studio.font_glyphs() if whole else self.names()
        masters = tuple(self.studio.masters) if self.every_master() else ()
        return (tuple(names), whole, self.studio.master, masters, self.studio.current)

    def _clear_census(self) -> None:
        self.census_scope = None
        self.census_layers.clear()
        self.census_list.clear()
        self.census_list.hide()
        self.show_current([])

    def refresh(self) -> None:
        """A different tab can change the master with this tab's signals blocked."""
        if self.census_scope is not None:
            try:
                changed = not self.targets.valid or self._scope() != self.census_scope
            except ERRORS:
                changed = True
            if changed:
                self._clear_census()
        super().refresh()

    def recount(self) -> None:
        """Rebuild the list without carrying ticks into a different scope."""
        self._clear_census()
        self._count_names()

    def _count_names(self) -> None:
        self.census_timer.stop()
        if self.targets.valid and (_get(self.scope.currentIndex) == 1 or self.names()):
            self.list_names()

    def chosen(self) -> list[str]:
        scope = self._scope()
        if self.census_scope is not None and self.census_scope != scope:
            self._clear_census()
            raise ValueError("The glyphs or masters changed. List anchor names again.")
        return list(scope[0])

    def rename_planner(self) -> model.Planner:
        return self.studio.rename_planner(
            _get(self.find.text), _get(self.replace.text), _on(self.regex)
        )

    def list_names(self) -> dict[str, list[int]]:
        """Read-only census: every anchor name with editable and auto layer counts."""

        def go() -> dict[str, list[int]]:
            scope = self._scope()
            if self.census_scope is not None and scope != self.census_scope:
                self._clear_census()
            checked = set(self.ticked())
            layers = {}
            counts = self.studio.census(
                scope[0], all_masters=self.every_master(), editable=layers
            )
            self.census_scope, self.census_layers = scope, layers
            self.census_list.clear()
            self.census_list.setVisible(bool(counts))
            for name, (editable, auto) in counts.items():
                item = QtGui.QListWidgetItem(
                    f"{name}  ({_count(editable, 'layer')}"
                    + (f", {auto} auto" if auto else "")
                    + ")"
                )
                item.setData(QtCore.Qt.UserRole, name)
                item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
                item.setCheckState(QtCore.Qt.Unchecked)
                if name in checked:
                    item.setCheckState(QtCore.Qt.Checked)
                self.census_list.addItem(item)
            self.studio.say(
                f"Found {_count(len(counts), 'anchor name')}. Tick names to delete."
                if counts
                else "No anchor names found."
            )
            return counts

        self.census_timer.stop()
        return self.guard(go)

    def ticked(self) -> list[str]:
        items = [self.census_list.item(i) for i in range(_get(self.census_list.count))]
        return [
            str(item.data(QtCore.Qt.UserRole))
            for item in items
            if _get(item.checkState) == QtCore.Qt.Checked
        ]

    def delete_planner(self) -> model.Planner:
        names = self.ticked()
        planner = self.studio.delete_planner(names)
        current = {}
        self.studio.census(
            self.chosen(), all_masters=self.every_master(), editable=current
        )
        if any(current.get(name) != self.census_layers.get(name) for name in names):
            self._clear_census()
            raise ValueError(
                "The layers with these anchors changed. List anchor names again."
            )
        return planner

    def run(
        self,
        action: str,
        planner: model.Planner,
        *,
        masters: Sequence[str] | None = None,
    ) -> bool:
        done = super().run(action, planner, masters=masters)
        if done and action == "delete anchors":
            status = self.studio.status
            self.list_names()
            self.studio.say(status)
        return done


class CleanupTab(Tab):
    """Complete Duplicates Finder and Remove Extraneous Mark Anchors."""

    CLEANUP = True

    def controls(self) -> None:
        self.scope = row(
            self.widget,
            self.page.inputs,
            "Scope",
            combo(self.widget, SCOPES),
            "Mark clean-up uses every master of the listed glyphs or the whole font.",
        )
        holder = QtGui.QHBoxLayout()
        self.layout.addLayout(holder)
        self.more.append(
            button(
                self.widget,
                holder,
                "Open duplicate finder",
                self.open_duplicates,
                "Opens the complete duplicate finder with its own whole-font or opening-selection scope, "
                "automatic-layer findings, protected-layer skips and checked one-step fix.",
            )
        )
        extra = QtGui.QHBoxLayout()
        self.pair(
            extra,
            "mark clean-up",
            self.studio.extraneous_planner,
            "remove extraneous anchors",
            "Lists bottom anchors on layers with _top and top anchors on layers with _bottom in every master.",
            "Marks with _top lose bottom and marks with _bottom lose top, in every master of the chosen glyphs.",
            caption="Clean up marks",
            masters=lambda: list(self.studio.masters) or None,
        )
        self.layout.addLayout(extra)

    def open_duplicates(self) -> Any:
        """Open the single checked duplicate-removal implementation."""
        from fontlabapp.core.scripting import anchor_duplicates_api

        return anchor_duplicates_api().show()

    def chosen(self) -> list[str]:
        return (
            self.studio.font_glyphs()
            if _get(self.scope.currentIndex) == 1
            else self.names()
        )


class OverlaysTab(Tab):
    """Cloud View, Duplicate Anchor Rings and the anchor table; reads only, never opens history."""

    WRITES = False
    COLUMNS = ("Glyph", "Master", "Anchor", "Position", "Note")

    def __init__(self, studio: Studio) -> None:
        super().__init__(studio)
        self.table.widget.hide()

    def bind(self) -> None:
        """Read only: one main button that runs the chosen view; no Preview or Apply."""
        self.studio.shell.set_actions(
            self.widget,
            refresh=self.studio.reload,
            more=self.more,
            replaces=self.views_buttons,
            primary=self.show_button,
        )

    def choose(self) -> None:
        for index, box in enumerate(self.blocks):
            box.setVisible(index == self.operation_index())

    def controls(self) -> None:
        self.clouds: dict[str, Any] = {}
        self.cloud_anchor = ""
        self.cloud_source: tuple | None = None
        owner = self.widget
        self.operation_box(
            "Choose what to show: one anchor on all outlines, stacked anchors or a list of all anchors."
        )
        box = self.block("Anchor cloud")
        cloud = QtGui.QHBoxLayout()
        self.anchor = row(
            owner,
            cloud,
            "Anchor",
            combo(owner, [CLOUD_DEFAULT], self._anchor_changed),
            "Choose an anchor ranked by its frequency across the listed glyphs and every master.",
        )
        show_cloud = button(
            owner,
            cloud,
            "Show cloud",
            self.show_cloud,
            "Superimposes outlines and marks the named anchor on the preview master. "
            "The table lists its positions in every master.",
        )
        self.layout_cloud = box
        box.addLayout(cloud)
        box = self.block("Stacked anchors")
        rings = QtGui.QHBoxLayout()
        anchors = self.block("Anchor list")
        listing = QtGui.QHBoxLayout()
        anchors.addLayout(listing)
        list_anchors = button(
            owner,
            listing,
            "List anchors",
            self.list_anchors,
            "Lists all anchors of the listed glyphs in every master, with coordinates in font units.",
        )
        from fontlabapp.core.scripting import anchors_api, anchors_view_types

        self.cloud_api = anchors_api()
        self.cloud_view = anchors_view_types().CloudView(owner)
        self.cloud_view.setMinimumHeight(0)
        self.cloud_view.before_draw = self.cloud_paint_guard
        self.cloud_view.on_error = self.cloud_failed
        set_help(
            self.cloud_view,
            "Anchor cloud",
            "Shows all selected outlines and the chosen anchor together in one panel per master. "
            "Ranges use rounded font-unit positions.",
        )
        self.layout.addWidget(self.cloud_view, 1)
        self.size = row(
            owner,
            rings,
            "Ring size",
            combo(owner, [str(size) for size in model.HANDLE_SIZES]),
            "Sets the spacing between rings in font units. Choose Show rings to see the new size.",
        )
        self.size.setCurrentIndex(1)
        show_rings = button(
            owner,
            rings,
            "Show rings",
            self.show_rings,
            "Lists stacked anchors in the preview master and draws rings on the first glyph. "
            "Anchors stack when both coordinates differ by less than one font unit.",
        )
        live = button(
            owner,
            rings,
            "Open live rings",
            self.open_live_rings,
            "Opens the live Glyph-window overlay across every occurrence and tool, with automatic refresh and counts.",
        )
        clear = button(
            owner,
            rings,
            "Clear overlay",
            self.clear,
            "Removes the cloud or rings and anchor highlights from the preview. The tables stay unchanged.",
        )
        box.addLayout(rings)
        self.views_buttons = [show_cloud, show_rings, list_anchors]
        holder = QtGui.QHBoxLayout()
        self.layout.addLayout(holder)
        self.show_button = button(
            owner,
            holder,
            "Show",
            lambda: self.views_buttons[self.operation_index()].click(),
            "Shows the chosen view: the anchor cloud, the stacked anchor rings or the anchor list.",
        )
        self.more = [live, clear, self.show_button]
        self.summary = note(owner, self.layout)
        self.anchor_table = fontui.glyph_table(list(ANCHOR_COLUMNS), owner)
        set_help(
            self.anchor_table.view,
            "Anchor positions",
            "Shows coordinates in font units for each master. Select a row to highlight that anchor on its glyph.",
        )
        self.anchor_table.row_selected.connect(self.anchor_chosen)
        self.layout.addWidget(self.studio.shell.embed(self.anchor_table), 1)

    def _overlay(self, overlay: Any, anchors: Sequence[str]) -> None:
        preview = self.studio.preview
        if preview is not None:
            preview.set_overlay(overlay)
            preview.highlight(anchors=anchors)

    def refresh(self) -> None:
        super().refresh()
        try:
            self.cloud_guard()
        except ERRORS:
            return
        if self.clouds:
            self._overlay(self.clouds.get(self.studio.master), [self.cloud_anchor])

    def _glyphs_changed(self) -> None:
        super()._glyphs_changed()
        self._discard_cloud()

    def _cloud_font(self) -> tuple[Any, str]:
        """Font and master of the cloud; cheap enough for every repaint."""
        package = self.studio.package()
        if [str(name) for name in package.masters] != self.studio.masters:
            raise ValueError("The masters changed. Refresh Anchor Studio.")
        return package.id, str(package.master)

    def _cloud_source(self, names: Sequence[str]) -> tuple:
        font = self._cloud_font()
        return font, self.cloud_api.source_values(
            self.studio.package(), list(names), list(self.studio.masters), list(names)
        )

    def _anchor_changed(self) -> None:
        if self.cloud_source is None:
            return
        try:
            self.cloud_guard(changing_anchor=True)
        except ERRORS:
            return
        self.show_cloud()

    def cloud_paint_guard(self) -> None:
        """Before each paint: same font, master, glyphs and anchor. Refresh compares outlines."""
        self.cloud_guard(painting=True)

    def cloud_guard(
        self, *, changing_anchor: bool = False, painting: bool = False
    ) -> None:
        """Refuse to show cached cloud geometry after its source changes."""
        if self.cloud_source is None:
            return
        names, selected, expected = self.cloud_source
        try:
            if (
                (not changing_anchor and str(_get(self.anchor.currentText)) != selected)
                or tuple(self.names()) != names
                or (
                    self._cloud_font() != expected[0]
                    if painting
                    else self._cloud_source(names) != expected
                )
            ):
                raise ValueError("Anchor cloud changed. Show cloud again.")
        except ERRORS as error:
            self.cloud_failed(str(error))
            raise

    def cloud_failed(self, _error: str) -> None:
        """Clear a failed cloud without replacing another tab's write status."""
        if self.cloud_source is not None:
            self._discard_cloud()
        self.summary.setText("Anchor cloud changed. Show cloud again.")

    def _discard_cloud(self) -> None:
        self.clouds, self.cloud_source = {}, None
        self.cloud_view.set_panels([])
        self.records = []
        self.table.set_rows([])
        self.table.widget.hide()
        self._overlay(None, ())
        self.summary.setText("")

    def show_cloud(self) -> list[tuple[str, str, float, float]]:
        def go() -> list[tuple[str, str, float, float]]:
            names = self.names()
            self._discard_cloud()
            self.studio.set_glyphs(names)
            glyphs = [self.studio.native_glyph(name) for name in names]
            choices = self.cloud_api.anchor_names(glyphs, self.studio.masters)
            chosen = str(_get(self.anchor.currentText))
            self.anchor.blockSignals(True)
            self.anchor.clear()
            self.anchor.addItems(choices)
            preferred = chosen if chosen in choices else CLOUD_DEFAULT
            if preferred in choices:
                self.anchor.setCurrentIndex(choices.index(preferred))
            self.anchor.blockSignals(False)
            selected = str(_get(self.anchor.currentText))
            anchor = selected or CLOUD_DEFAULT
            before = self._cloud_source(names)
            overlays, _ = self.studio.cloud(anchor, names)
            panels = self.cloud_api.cloud_panels(glyphs, self.studio.masters, anchor)
            if self._cloud_source(names) != before:
                raise ValueError("Anchor cloud changed during scan. Show cloud again.")
            points = [
                (glyph, master, x, y)
                for master, _, master_points in panels
                for glyph, x, y in master_points
            ]
            self.clouds, self.cloud_anchor = overlays, anchor
            self.cloud_source = (tuple(names), selected, before)
            self.cloud_view.set_panels(panels)
            if names:
                self.studio.show_glyph(names[0])
            self._overlay(overlays.get(self.studio.master), [anchor])
            self.records = [(glyph, master, (master, anchor, model.point_text(x, y), ""))
                            for glyph, master, x, y in points]  # fmt: skip
            self.table.set_rows(self.records)
            self.table.widget.setVisible(bool(self.records))
            spread = model.extremes([(x, y) for _, _, x, y in points])
            masters = len({master for _, master, _, _ in points})
            self.summary.setText(
                f"{_count(len(points), anchor + ' anchor')} on {_count(masters, 'master')}"
                + (f": {spread}" if spread else "")
            )
            return points

        return self.guard(go)

    def show_rings(self) -> list[tuple[str, str, Any]]:
        def go() -> list[tuple[str, str, Any]]:
            names = self.names()
            self.studio.set_glyphs(names)
            size = model.HANDLE_SIZES[_get(self.size.currentIndex)]
            shown = names[0] if names else ""
            overlay, found = self.studio.rings(shown, size, names)
            self.clouds, self.cloud_source = {}, None
            self.cloud_view.set_panels([])
            if shown:
                self.studio.show_glyph(shown)
            self._overlay(
                overlay, sorted({pin.name for glyph, _, pin in found if glyph == shown})
            )
            self.records = [(glyph, master, (master, pin.name, model.point_text(pin.x, pin.y), "stacked"))
                            for glyph, master, pin in found]  # fmt: skip
            self.table.set_rows(self.records)
            self.table.widget.setVisible(bool(self.records))
            self.summary.setText(
                f"{_count(len(found), 'stacked anchor')} in {_count(len({g for g, _, _ in found}), 'glyph')}"
            )
            return found

        return self.guard(go)

    def open_live_rings(self) -> Any:
        """Open the complete live Glyph-window overlay."""
        from fontlabapp.core.scripting import (
            canvas_anchor_rings_dialog_type,
            show_script_dialog,
        )

        return show_script_dialog(
            canvas_anchor_rings_dialog_type(), "canvas_duplicate_anchor_rings"
        )

    def list_anchors(self) -> list[tuple[str, str, str, float, float]]:
        """Fill the sortable anchor table: one row per anchor per master."""

        def go() -> list[tuple[str, str, str, float, float]]:
            names = self.names()
            self.studio.set_glyphs(names)
            rows = self.studio.anchor_rows(names)
            self.show_current(rows)
            self.summary.setText(
                f"{_count(len(rows), 'anchor')} in {_count(len(set(names)), 'glyph')}"
            )
            return rows

        return self.guard(go)

    def show_current(self, rows: Sequence[tuple[str, str, str, float, float]]) -> None:
        self.anchor_table.set_rows(
            [
                (glyph, master, (master, name, x, y))
                for glyph, master, name, x, y in rows
            ]
        )

    def anchor_chosen(self, name: str, layer: Any = None) -> None:
        """Show the chosen row's glyph on its master and highlight that anchor."""
        table = self.anchor_table
        index = table.view.currentIndex()
        if not name or index is None or not index.isValid():
            return
        anchor = table.rows[table.proxy.mapToSource(index).row()].values[1]
        self.clouds = {}
        self.row_chosen(name, layer)
        preview = self.studio.preview
        if preview is not None:
            preview.highlight(anchors=[anchor])

    def clear(self) -> None:
        self.clouds, self.cloud_source = {}, None
        self.cloud_view.set_panels([])
        self._overlay(None, ())
        self.summary.setText("")


TAB_CLASSES = (
    ("Place", PlaceTab),
    ("Align", AlignTab),
    ("Rename & delete", RenameTab),
    ("Clean-up", CleanupTab),
    ("Overlays", OverlaysTab),
)

__all__ = [
    "TAB_CLASSES",
    "AlignTab",
    "CleanupTab",
    "OverlaysTab",
    "PlaceTab",
    "RenameTab",
    "Tab",
    "records",
]
