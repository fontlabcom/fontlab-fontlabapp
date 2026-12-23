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

from .._kerning import ERRORS
from .._kerning_ui import AUTO_BASES_HELP, GlyphTargets, button, check, combo, line_edit, row, spin
from .._kerning_ui import get as _get
from . import APP, model
from .session import NO_FONT, Row, Studio

ANCHOR_COLUMNS = ("Glyph", "Master", "Anchor", "x", "y")
PLAN_COLUMNS = ("Glyph", "Master", "Anchor", "Before", "After", "Note")
LISTED_GLYPHS = 300  # limit the opening tables like Spacing Studio, never the glyph fields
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
        self.widget = QtGui.QWidget()
        self.layout = QtGui.QVBoxLayout(self.widget)
        self.records: list[tuple[str, str | None, tuple[Any, ...]]] = []
        owner = self.widget
        glyphs = QtGui.QHBoxLayout()
        self.glyphs_field = row(
            owner,
            glyphs,
            "Glyphs",
            line_edit(owner, placeholder="A B /Aacute"),
            "Type glyph names separated by spaces, commas or slashes. "
            "Whole font overrides this list for renaming, deletion and clean-up.",
        )
        self.targets = GlyphTargets(self.glyphs_field, studio.say)
        button(
            owner,
            glyphs,
            "Use font selection",
            self.use_selection,
            "Replaces this list with the Font window selection or the current glyph. "
            "The preview shows the first glyph.",
        )
        self.layout.addLayout(glyphs)
        masters = QtGui.QHBoxLayout()
        self.master_box = row(
            owner,
            masters,
            "Master",
            combo(owner, []),
            "Shows this master in the preview on every tab. "
            "Clean-up always uses every master and optical alignment uses only this one.",
        )
        self.master_box.currentIndexChanged.connect(lambda *args: self._master_changed())
        hints = QtGui.QHBoxLayout()
        self.all_masters = check(
            owner,
            hints if self.CLEANUP else masters,
            "All masters",
            False,
            help="Remove hints from the listed glyphs in every master. Clean-up itself always uses every master."
            if self.CLEANUP
            else "Include every master of each glyph in this tab’s actions. Optical alignment always uses the preview master.",
        )
        self.all_masters.setVisible(self.WRITES)
        self.allow_bases = check(
            owner,
            masters,
            "Edit bases of auto glyphs",
            False,
            help=AUTO_BASES_HELP,
        )
        self.allow_bases.setVisible(self.WRITES)
        self.write_note = QtGui.QLabel("", owner)
        self.write_note.setWordWrap(True)
        masters.addWidget(self.write_note, 1)
        self.layout.addLayout(masters)
        self.controls()
        if self.WRITES:
            hints.addWidget(QtGui.QLabel("Hinted layers are skipped.", owner), 1)
            remove = button(
                owner,
                hints,
                "Remove PostScript hints",
                self.remove_hints,
                "Removes PostScript hints from the listed glyphs in the chosen masters, "
                "even when Whole font is selected. Each layer has its own Undo step.",
            )
            self.targets.writes.append(remove)
            self.layout.addLayout(hints)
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
        self.layout.addWidget(studio.shell.embed(self.table), 1)
        self.glyphs_field.textChanged.connect(lambda *args: self._glyphs_changed())
        studio.views.append(self.refresh)

    def controls(self) -> None:  # pragma: no cover - overridden
        pass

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

    def _master_note(self) -> None:
        studio = self.studio
        if not studio.master:
            self.write_note.setText(NO_FONT)
        elif self.CLEANUP:
            self.write_note.setText("Clean-up uses every master.")
        elif self.WRITES:
            self.write_note.setText(f"{studio.master} unless All masters is on.")
        else:
            self.write_note.setText(f"Preview only · {studio.master}")

    def read_current(self, names: list[str]) -> None:
        """A missing glyph on another tab must not overwrite the result of an edit."""
        try:
            self.show_current(
                self.studio.anchor_rows(names[:LISTED_GLYPHS], all_masters=not self.WRITES)
            )
        except ERRORS as error:
            self.show_current([])
            self.write_note.setText(str(error))

    def show_current(self, anchors: Sequence[tuple[str, str, str, float, float]]) -> None:
        """Show the current positions only until a preview replaces them."""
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
        self.master_box.blockSignals(True)
        self.master_box.clear()
        self.master_box.addItems(list(studio.masters))
        if studio.master in studio.masters:
            self.master_box.setCurrentIndex(studio.masters.index(studio.master))
        self.master_box.blockSignals(False)
        self._master_note()
        if self.WRITES and studio.master and not self.records and self.targets.valid and self.names():
            self.read_current(self.names())
        else:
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

    def show_rows(self, rows: Sequence[Row]) -> None:
        self.records = records(rows)
        self.table.set_rows(self.records)

    def chosen(self) -> list[str]:
        """The glyphs an action reads or writes (tabs with a scope widen it)."""
        return self.names()

    def preview(self, planner: model.Planner, *, masters: Sequence[str] | None = None) -> list[Row]:
        """Plan ``planner`` without writing; the table shows every change and skip."""
        names = self.chosen()
        self.studio.set_glyphs(names)
        rows = self.studio.plan(planner, names, all_masters=self.every_master(), masters=masters)
        self.show_rows(rows)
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
        chosen = self.chosen()
        self.studio.set_glyphs(chosen)
        done = self.studio.apply(action, planner, chosen, all_masters=self.every_master(), masters=masters,
                                 allow_bases=self.bases_allowed())  # fmt: skip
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
        names = self.names()
        self.studio.set_glyphs(names)
        removed = self.studio.remove_hints(names, all_masters=self.every_master())
        if removed:
            self.studio.say(f"Removed PostScript hints from {_count(removed, 'layer')}.")
        return removed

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
    ) -> None:
        """Keep the original Undo label even when the button uses a shorter name."""
        button(
            self.widget,
            layout,
            f"Preview {subject}",
            lambda: self.guard(lambda: self.preview(planner(), masters=masters())),
            preview_help + " The font stays unchanged.",
        )
        write = button(
            self.widget,
            layout,
            caption or action.capitalize(),
            lambda: self.guard(lambda: self.run(action, planner(), masters=masters())),
            apply_help + " Skips hinted and automatic layers. The edit takes one Undo step. "
            "Undo cannot restore anchors or locks on rebuilt automatic glyphs.",
        )
        self.targets.writes.append(write)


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
        centre = QtGui.QHBoxLayout()
        self.centre_names = row(
            owner,
            centre,
            "Centre",
            line_edit(owner, CENTRE_DEFAULT, "top, bottom"),
            "Names of existing anchors to move horizontally, separated by spaces or commas.",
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
        self.layout.addLayout(centre)
        slant = QtGui.QHBoxLayout()
        self.angle = row(
            owner,
            slant,
            "Italic angle",
            spin(owner, *ANGLE_RANGE, 0, suffix="°"),
            "Slant the reference line by this many degrees. Negative values lean right.",
        )
        button(
            owner,
            slant,
            "Use font angle",
            self.use_italic_angle,
            "Fills in the font’s italic angle rounded to whole degrees.",
        )
        self.pair(
            slant,
            "centring",
            self.centre_planner,
            "centre anchors",
            "Shows where the named anchors would move horizontally on the listed glyphs.",
            "Moves the named anchors sideways on the listed glyphs in the chosen masters.",
        )
        self.layout.addLayout(slant)
        snap = QtGui.QHBoxLayout()
        self.snap_names = row(
            owner,
            snap,
            "Snap",
            line_edit(owner, CLOUD_DEFAULT, "top"),
            "Names of existing anchors to move vertically, separated by spaces or commas.",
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
        self.layout.addLayout(snap)
        snap_actions = QtGui.QHBoxLayout()
        self.pair(
            snap_actions,
            "snapping",
            self.snap_planner,
            "snap anchors",
            "Shows the new heights for the named anchors in each chosen master.",
            "Moves the named anchors on the listed glyphs to each master’s metric plus the offset, keeping x.",
        )
        self.layout.addLayout(snap_actions)
        grid = QtGui.QHBoxLayout()
        self.round_names = row(
            owner,
            grid,
            "Round",
            line_edit(owner, placeholder="all anchors"),
            "Type anchor names separated by spaces or commas. Leave blank to round every anchor.",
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
        self.layout.addLayout(grid)
        rounding = QtGui.QHBoxLayout()
        self.pair(
            rounding,
            "rounding",
            self.round_planner,
            "round anchors",
            "Shows the anchor coordinates that would change on the listed glyphs.",
            "Rounds the ticked coordinates to the grid on the listed glyphs in the chosen masters.",
        )
        self.layout.addLayout(rounding)
        optical = QtGui.QHBoxLayout()
        optical.addWidget(QtGui.QLabel("Preview master only", owner))
        self.pair(
            optical,
            "optical centre",
            self.studio.optical_planner,
            "align top optically",
            "Shows the optical centre estimated from the ink of each listed glyph in the preview master.",
            "Moves each existing top anchor sideways to the optical centre in the preview master only.",
            masters=lambda: [self.studio.master] if self.studio.master else None,
        )
        self.layout.addLayout(optical)

    def use_italic_angle(self) -> float:
        angle = self.guard(self.studio.italic_angle)
        if angle is not False:
            self.angle.setValue(int(round(angle)))
        return angle

    def centre_planner(self) -> model.Planner:
        reference = model.REFERENCES[_get(self.reference.currentIndex)][1]
        fraction = _value(self.fraction) / 100
        return self.studio.centre_planner(model.parse_names(_text(self.centre_names)), reference, fraction,
                                          float(_value(self.angle)))  # fmt: skip

    def snap_planner(self) -> model.Planner:
        attribute = model.METRICS[_get(self.metric.currentIndex)][1]
        return self.studio.snap_planner(model.parse_names(_text(self.snap_names)), attribute,
                                        float(_value(self.snap_offset)))  # fmt: skip

    def round_planner(self) -> model.Planner:
        return self.studio.round_planner(_value(self.step), _on(self.do_x), _on(self.do_y),
                                         model.parse_names(_text(self.round_names)))  # fmt: skip


class RenameTab(Tab):
    """Rename Bulk and Delete By Name over the glyph list or the whole font."""

    def controls(self) -> None:
        owner = self.widget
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
        self.layout.addLayout(rename)
        actions = QtGui.QHBoxLayout()
        self.scope = row(
            owner,
            actions,
            "Scope",
            combo(owner, SCOPES),
            "List, rename or delete anchors in the listed glyphs or the whole font.",
        )
        self.pair(
            actions,
            "renaming",
            self.rename_planner,
            "rename anchors",
            "Lists proposed names and conflicts in the chosen glyphs and masters.",
            "Renames matching anchors in the chosen glyphs and masters, keeping their positions.",
        )
        self.layout.addLayout(actions)
        delete = QtGui.QHBoxLayout()
        button(
            owner,
            delete,
            "List anchor names",
            self.list_names,
            "Counts layers with each anchor name in the chosen glyphs and masters. Clears all ticks.",
        )
        self.pair(
            delete,
            "deletion",
            self.delete_planner,
            "delete anchors",
            "Lists the anchors with ticked names that would be removed from the chosen layers.",
            "Deletes every anchor with a ticked name in the chosen glyphs and masters.",
        )
        self.layout.addLayout(delete)
        self.census_list = QtGui.QListWidget(owner)
        self.census_list.setAccessibleName("Anchor names")
        set_help(
            self.census_list,
            "Anchor names",
            "Tick the names to delete. Counts show layers with that name, with automatic layers counted separately.",
        )
        self.census_list.hide()
        self.layout.addWidget(self.census_list, 1)

    def chosen(self) -> list[str]:
        return self.studio.font_glyphs() if _get(self.scope.currentIndex) == 1 else self.names()

    def rename_planner(self) -> model.Planner:
        return self.studio.rename_planner(
            _get(self.find.text), _get(self.replace.text), _on(self.regex)
        )

    def list_names(self) -> dict[str, list[int]]:
        """Read-only census: every anchor name with editable and auto layer counts."""

        def go() -> dict[str, list[int]]:
            counts = self.studio.census(self.chosen(), all_masters=self.every_master())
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
                self.census_list.addItem(item)
            self.studio.say(
                f"Found {_count(len(counts), 'anchor name')}. Tick names to delete."
                if counts
                else "No anchor names found."
            )
            return counts

        return self.guard(go)

    def ticked(self) -> list[str]:
        items = [self.census_list.item(i) for i in range(_get(self.census_list.count))]
        return [
            str(item.data(QtCore.Qt.UserRole))
            for item in items
            if _get(item.checkState) == QtCore.Qt.Checked
        ]

    def delete_planner(self) -> model.Planner:
        return self.studio.delete_planner(self.ticked())


class CleanupTab(Tab):
    """Duplicates Finder and Remove Extraneous Mark Anchors."""

    CLEANUP = True

    def controls(self) -> None:
        settings = QtGui.QHBoxLayout()
        self.scope = row(
            self.widget,
            settings,
            "Scope",
            combo(self.widget, SCOPES),
            "Both clean-up actions use every master of the listed glyphs or the whole font.",
        )
        self.coincident = check(
            self.widget,
            settings,
            "Also remove overlapping anchors",
            False,
            help="For different names at the same rounded position, keep only the first. "
            "This applies to anchors outside duplicate name groups.",
        )
        self.layout.addLayout(settings)
        duplicates = QtGui.QHBoxLayout()
        self.pair(
            duplicates,
            "duplicates",
            lambda: self.studio.duplicates_planner(_on(self.coincident)),
            "remove duplicate anchors",
            "Lists repeated names, numbered copies such as top.1 when top exists, and overlaps in every master.",
            "Keeps the first anchor in each duplicate group in every master of the chosen glyphs.",
            caption="Remove duplicates",
            masters=lambda: list(self.studio.masters) or None,
        )
        self.layout.addLayout(duplicates)
        extra = QtGui.QHBoxLayout()
        self.layout.addWidget(
            QtGui.QLabel("Marks with _top lose bottom. Marks with _bottom lose top.", self.widget)
        )
        self.pair(
            extra,
            "mark clean-up",
            self.studio.extraneous_planner,
            "remove extraneous anchors",
            "Lists bottom anchors on layers with _top and top anchors on layers with _bottom in every master.",
            "Removes bottom where _top exists and top where _bottom exists in every master of the chosen glyphs.",
            caption="Clean up marks",
            masters=lambda: list(self.studio.masters) or None,
        )
        self.layout.addLayout(extra)

    def chosen(self) -> list[str]:
        return self.studio.font_glyphs() if _get(self.scope.currentIndex) == 1 else self.names()


class OverlaysTab(Tab):
    """Cloud View, Duplicate Anchor Rings and the anchor table; reads only, never opens history."""

    WRITES = False
    COLUMNS = ("Glyph", "Master", "Anchor", "Position", "Note")

    def __init__(self, studio: Studio) -> None:
        super().__init__(studio)
        self.table.widget.hide()

    def controls(self) -> None:
        self.clouds: dict[str, Any] = {}
        self.cloud_anchor = ""
        owner = self.widget
        cloud = QtGui.QHBoxLayout()
        self.anchor = row(
            owner,
            cloud,
            "Anchor",
            line_edit(owner, CLOUD_DEFAULT, "top"),
            "Name to compare across the listed glyphs. A blank field uses top.",
        )
        button(
            owner,
            cloud,
            "Show cloud",
            self.show_cloud,
            "Superimposes outlines and marks the named anchor on the preview master. "
            "The table lists its positions in every master.",
        )
        button(
            owner,
            cloud,
            "List anchors",
            self.list_anchors,
            "Lists all anchors of the listed glyphs in every master, with coordinates in font units.",
        )
        self.layout.addLayout(cloud)
        rings = QtGui.QHBoxLayout()
        self.size = row(
            owner,
            rings,
            "Ring size",
            combo(owner, [str(size) for size in model.HANDLE_SIZES]),
            "Sets the spacing between rings in font units. Choose Show rings to see the new size.",
        )
        self.size.setCurrentIndex(1)
        button(
            owner,
            rings,
            "Show rings",
            self.show_rings,
            "Lists stacked anchors in the preview master and draws rings on the first glyph. "
            "Anchors stack when both coordinates differ by less than one font unit.",
        )
        button(
            owner,
            rings,
            "Clear overlay",
            self.clear,
            "Removes the cloud or rings and anchor highlights from the preview. The tables stay unchanged.",
        )
        self.layout.addLayout(rings)
        self.summary = QtGui.QLabel("", owner)
        self.summary.setWordWrap(True)
        self.layout.addWidget(self.summary)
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
        if self.clouds:
            self._overlay(self.clouds.get(self.studio.master), [self.cloud_anchor])

    def show_cloud(self) -> list[tuple[str, str, float, float]]:
        def go() -> list[tuple[str, str, float, float]]:
            names = self.names()
            self.studio.set_glyphs(names)
            anchor = _text(self.anchor) or CLOUD_DEFAULT
            overlays, points = self.studio.cloud(anchor, names)
            self.clouds, self.cloud_anchor = overlays, anchor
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
            self.clouds = {}
            if shown:
                self.studio.show_glyph(shown)
            self._overlay(overlay, sorted({pin.name for glyph, _, pin in found if glyph == shown}))
            self.records = [(glyph, master, (master, pin.name, model.point_text(pin.x, pin.y), "stacked"))
                            for glyph, master, pin in found]  # fmt: skip
            self.table.set_rows(self.records)
            self.table.widget.setVisible(bool(self.records))
            self.summary.setText(
                f"{_count(len(found), 'stacked anchor')} in {_count(len({g for g, _, _ in found}), 'glyph')}"
            )
            return found

        return self.guard(go)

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
            [(glyph, master, (master, name, x, y)) for glyph, master, name, x, y in rows]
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
        self.clouds = {}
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
