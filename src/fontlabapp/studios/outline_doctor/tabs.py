# this_file: src/fontlabapp/studios/outline_doctor/tabs.py
# SPDX-License-Identifier: Apache-2.0
"""Outline Doctor tabs: Scan plus one fix tab each for Handles, Points, Segments and Overlaps.

What: every tab reuses the Transform Studio ``Tab`` layout (glyph field,
Preview master, All masters, the hinted-layer opt-in and the result table)
and adds a check chooser with that check's own options. Scan runs any check
read-only (reports can cover the whole font); fix tabs offer Preview (ghost,
no writes) and Apply (one Undo step). Choosing a check sets its default
master scope; structural fixes also show Keep masters compatible.
Why: ``__init__`` builds these through ``TAB_CLASSES``.
"""

from collections.abc import Sequence
from typing import Any

from fontlabapp.core.scripting import ALL_ATTACHED, ATTACHED_HELP, ATTACHED_NOTE
from fontlabapp.qt.help import set_help

from ..transform_studio.tabs import (
    Tab,
    _button,
    _check,
    _combo,
    _dspin,
    _index,
    _number,
    _on,
)
from .checks import TABS, in_tab
from .model import Check, Option, plural
from .session import Row, _only_attached, _skipped, linked_preview

COLUMNS = ("Glyph", "Master", "Item", "Now", "After", "Note")
COMPATIBLE_LABEL = "Keep masters compatible"
WHOLE_FONT_LABEL = "Whole font"
LISTED_GLYPHS = 300  # Limit only the opening list, never the glyph field or a check.

COMPATIBLE_HELP = (
    "Skips glyphs with locked or automatic masters or mismatched changes. "
    "Choose All masters when the same change is needed throughout."
)
CONVERSION_HELP = (
    "Skips glyphs without a selected layer. In each glyph’s first selected occurrence, "
    "select nodes to limit the change to their contours. With no nodes selected, "
    "all closed PostScript contours in that glyph are included."
)
CHECK_HELP = {
    "make_compatible": "Turns lines into cubics where other masters have curves. Skips glyphs with locked or automatic masters.",
    "open_contours": "Lists open contours and the gap between their ends in font units.",
    "near_miss": "Finds nearly horizontal or vertical segments, lengths close to stem widths and nodes near alignment lines.",
    "dangerous_offcurves": "Finds handles so close to their curve that rounding could cause problems.",
    "fix_zero_handles": "Turns cubic curves into lines when both handles lie within half a unit of their nodes.",
    "retract_handles": "Moves cubic handles onto their nodes without removing them.",
    "add_extremes": "Adds nodes at the left, right, top and bottom extremes of closed cubic curves.",
    "delete_close_points": "Merges the ends of short segments, leaving at least three on-curve nodes per closed contour.",
    "round_coordinates": "Snaps nodes and handles to a grid in the chosen masters.",
    "straighten_short_curves": "Replaces short, nearly straight cubic curves with lines between the end nodes.",
    "curve_all_straights": "Turns lines into cubic curves and makes all on-curve nodes smooth. " + CONVERSION_HELP,
    "straighten_all_curves": "Removes handles to turn cubic curves into lines. " + CONVERSION_HELP,
    "remove_overlap": "Merges overlapping contours within each element. Rebuilding the element can lose node and contour names and change its appearance.",
    "delete_small_contours": "Removes closed contours below the area limit. Open contours stay.",
    "delete_duplicate_contours": "Keeps the first copy of each closed contour. Reversed copies stay because they may cancel the fill.",
    "correct_direction": "Reverses closed contours where needed so counters run opposite to the surrounding outlines.",
    "optimize_start_points": "Starts each closed contour at its lowest on-curve node, choosing the leftmost in a tie.",
    "simplify_selected_nodes": "Removes every second selected node on straight-sided contours. Open ends stay in place.",
}
OPTION_HELP = {
    "Closer than": "Flags handles closer than this distance to the curve, in font units.",
    "Smaller than": "Removes closed contours with less than this area in square font units. Contours exactly at the limit stay.",
    "Extend single handles to ⅓": "Moves a single collapsed handle a third of the way towards the opposite handle. This can change the curve slightly.",
    "Selected nodes only": "Retracts only handles attached to on-curve nodes selected in the preview master. Other masters use the corresponding nodes.",
    "Distance up to": "Merges segments up to this length in font units. Curves are measured along the arc.",
    "Grid": "Rounds coordinates to the nearest multiple of this many font units.",
    "Anchors": "Also rounds anchor positions. A layer is kept if an anchor would move to the origin.",
    "Component offsets": "Also rounds the horizontal and vertical positions of components in the chosen layers. " + ATTACHED_HELP,
    "Chord up to": "The greatest distance in font units between the two end nodes of a curve to straighten.",
    "Handles within": "Both handles must lie within this many font units of the line between the end nodes.",
    "Tolerance": "The largest difference allowed in each coordinate of matching nodes, in font units. Zero requires an exact match.",
    "Match preview master": "Uses the same start node number as the preview master when the contours have equal node counts.",
}


def records(rows: Sequence[Row]) -> list[tuple[str, str, tuple[str, ...]]]:
    """Table rows: one per issue, or one per layer without issues."""
    out = []
    for row in rows:
        if not row.issues:
            out.append(
                (
                    row.glyph,
                    row.master,
                    (row.master, "", "", "", row.note or "no change"),
                )
            )
        for issue in row.issues:
            note = (issue.problem if issue.problem != "gap" else "") or row.note
            new = issue.new
            if new == ATTACHED_NOTE:
                new, note = "", ATTACHED_NOTE
            out.append(
                (
                    row.glyph,
                    row.master,
                    (row.master, issue.name, issue.old, new, note),
                )
            )
    return out


class CheckTab(Tab):
    """A tab with a check chooser; subclasses set ``TAB``."""

    TAB = ""
    COLUMNS = COLUMNS
    BASES = True  # the tick shows only for checks whose original offered it

    def __init__(self, studio: Any) -> None:
        super().__init__(studio)
        self.write_note.hide()
        if self.TAB == "Scan":
            self.allow_hinted.hide()
            self.hint_note.setText("Scan includes hinted layers.")
            set_help(
                self.master_box,
                "Preview master",
                "Scan checks this master unless All masters is on. Choose a result to see that glyph and master.",
            )
            set_help(
                self.table.view,
                "Scan results",
                "Shows what the check found in each layer. Choose a row to see the glyph and any highlighted nodes.",
            )
        set_help(
            self.table.filter_box,
            "Filter",
            "Shows rows matching your text. Filtering leaves the glyphs and masters chosen above unchanged.",
        )
        if studio.glyphs:
            self.records = [
                (name, None, ("", "", "", "", ""))
                for name in studio.glyphs[:LISTED_GLYPHS]
            ]

    def controls(self) -> None:
        self.checks: tuple[Check, ...] = in_tab(self.TAB)
        self.inputs: dict[str, dict[str, Any]] = {}
        self.option_rows: dict[str, Any] = {}
        top = self.line()
        self.check_box = _combo(
            self.widget, top, "Check", [c.title for c in self.checks]
        )
        self.check_box.currentIndexChanged.connect(lambda *args: self.check_changed())
        self.compatible = _check(
            self.widget, top, COMPATIBLE_LABEL, True, help=COMPATIBLE_HELP
        )
        self.extra(top)
        for check in self.checks:
            row = self.line()
            self.inputs[check.key] = {
                option.key: self.option(row, option) for option in check.options
            }
            self.option_rows[check.key] = row
        self.actions(self.line())
        self.check_changed()

    def extra(self, layout: Any) -> None:
        pass

    def option(self, layout: Any, option: Option) -> Any:
        text = OPTION_HELP[option.label]
        if option.kind == "tick":
            return _check(
                self.widget, layout, option.label, bool(option.default), help=text
            )
        return _dspin(
            self.widget,
            layout,
            option.label,
            (option.low, option.high),
            float(option.default),
            option.decimals,
            option.suffix,
            help=text,
        )

    def check(self) -> Check:
        return self.checks[max(0, _index(self.check_box))]

    def options(self) -> dict[str, Any]:
        check = self.check()
        values = {}
        for option in check.options:
            box = self.inputs[check.key][option.key]
            values[option.key] = _on(box) if option.kind == "tick" else _number(box)
        return values

    def check_changed(self) -> None:
        """Show the chosen check's options and set its original master scope."""
        check = self.check()
        set_help(self.check_box, "Check", CHECK_HELP[check.key])
        for key, row in self.option_rows.items():
            for i in range(row.count()):
                widget = row.itemAt(i).widget()
                if widget is not None:
                    widget.setVisible(key == check.key)
        self.all_masters.setChecked(check.scope == "all")
        self.compatible.setVisible(check.structural)
        self.compatible.setChecked(True)
        self.allow_bases.setVisible(check.bases)
        self.allow_bases.setChecked(False)

    def keep_compatible(self) -> bool:
        return _on(self.compatible)

    def show_rows(self, rows: Sequence[Row]) -> None:
        self.rows = list(rows)
        self.records = records(rows)
        self.table.set_rows(self.records)

    def row_chosen(self, name: str, layer: Any = None) -> None:
        """Load the chosen row's glyph and highlight its issue (and any planned ghost); never writes."""
        super().row_chosen(name, layer)
        if name:
            self.studio.ghost(getattr(self, "rows", ()), name)


class ScanTab(CheckTab):
    """Run any check read-only; reports can cover the whole font."""

    TAB = "Scan"

    def extra(self, layout: Any) -> None:
        self.whole_font = _check(
            self.widget,
            layout,
            WHOLE_FONT_LABEL,
            False,
            help="Scan checks every glyph in the chosen masters. Remove PostScript hints still acts only on the named glyphs.",
        )

    def check_changed(self) -> None:
        super().check_changed()
        self.compatible.setVisible(False)
        self.whole_font.setChecked(self.check().whole_font)

    def actions(self, layout: Any) -> None:
        _button(
            self.widget,
            layout,
            "Scan",
            lambda: self.guard(self.scan),
            help="Lists problems in the chosen glyphs and masters, including hinted layers. Scanning leaves the font unchanged.",
        )

    def scan(self) -> list[Row]:
        names = [] if _on(self.whole_font) else self.names()
        self.studio.set_glyphs(names)
        rows = self.studio.scan(self.check(), self.options(), names or None, all_masters=self.every_master(),
                                whole_font=_on(self.whole_font))  # fmt: skip
        self.show_rows(rows)
        return rows


def _edit_count(rows: Sequence[Row]) -> int:
    if any(row.problem for row in rows):
        return 0
    return sum(len(row.edits) for row in rows if not row.note)


def _nothing_to_change(rows: Sequence[Row]) -> str:
    if _only_attached(rows):
        return "Nothing to change. " + ALL_ATTACHED
    reasons = dict.fromkeys(
        f"{r.glyph}: {i.problem or i.new}"
        for r in rows
        if not r.note
        for i in r.issues
        if i.edit is None and (i.problem or i.new)
    )
    return "Nothing to change." + (" " + "; ".join(reasons) if reasons else "")


class FixTab(CheckTab):
    """Preview (ghost, no writes) and Apply (one Undo step) for the tab's fixes."""

    fix_button: Any = None
    reviewed: Sequence[Row] | None = None

    def check_changed(self) -> None:
        super().check_changed()
        self.reviewed = None
        self.fix_button.setEnabled(self.targets.valid)

    def actions(self, layout: Any) -> None:
        _button(
            self.widget,
            layout,
            "Preview",
            lambda: self.guard(self.preview_fix),
            help="Lists the proposed fixes in the chosen masters and shows the first glyph without changing it.",
        )
        write = _button(
            self.widget,
            layout,
            "Apply",
            lambda: self.guard(self.apply_fix),
            help="Checks the listed glyphs again and fixes them in the chosen masters in one Undo step. Hinted layers are skipped unless you allow them.",
        )
        self.fix_button = write
        self.targets.writes.append(write)

    def _kwargs(self) -> dict[str, Any]:
        return {"all_masters": self.every_master(), "compatible": self.keep_compatible(),
                "allow_hinted": self.hinted_allowed(), "allow_bases": self.check().bases and self.bases_allowed()}  # fmt: skip

    def preview_fix(self) -> list[Row]:
        names = self.names()
        self.studio.set_glyphs(names)
        kwargs = self._kwargs()
        kwargs.pop("allow_bases")
        rows = self.studio.plan(self.check(), self.options(), names, **kwargs)
        self.show_rows(rows)
        self.reviewed = rows
        edits = _edit_count(rows)
        if self.fix_button is not None:
            self.fix_button.setEnabled(self.targets.valid and edits > 0)
        if edits:
            note = linked_preview(rows)
            layers = sum(bool(row.edits) for row in rows if not row.note)
            message = f"Preview shows {plural(edits, 'change')} across {plural(layers, 'layer')}. The font is unchanged."
            if note:
                message += f"\n{note}"
        else:
            message = _nothing_to_change(rows)
        self.studio.say(message + ("." if message[-1:].isalnum() else "") + _skipped(rows))
        if names:
            self.studio.show_glyph(names[0])
            self.studio.ghost(rows, names[0])
        return rows

    def apply_fix(self) -> bool:
        names = self.names()
        self.studio.set_glyphs(names)
        done = self.studio.fix(
            self.check(),
            self.options(),
            names,
            reviewed=self.reviewed,
            **self._kwargs(),
        )
        if done:
            self.reviewed = None
        self.show_rows(self.studio.rows)
        if self.fix_button is not None and _only_attached(self.rows):
            self.fix_button.setEnabled(False)
        if names:
            self.studio.show_glyph(names[0])
        return done


def _fix_tab(title: str) -> type:
    return type(
        f"{title}Tab", (FixTab,), {"TAB": title, "__doc__": f"The {title} fixes."}
    )


TAB_CLASSES = [("Scan", ScanTab), *[(title, _fix_tab(title)) for title in TABS[1:]]]
