# this_file: src/fontlabapp/studios/outline_doctor/tabs.py
# SPDX-License-Identifier: Apache-2.0
"""Outline Doctor tabs: Scan plus one fix tab each for Handles, Points, Segments and Overlaps.

What: every tab reuses the Transform Studio ``Tab`` layout (glyphs and masters
at the left, the result table in the middle, the safety options at the right)
and adds a check chooser with that check's own options. Scan runs any check
read-only (reports can cover the whole font); fix tabs offer Preview (ghost,
no writes) and Apply (one Undo step). Choosing a check sets its default
master scope; structural fixes also show Keep masters compatible.
Why: ``__init__`` builds these through ``TAB_CLASSES``.
"""

from collections.abc import Sequence
from typing import Any

from PythonQt import QtGui

from fontlabapp.core.scripting import ATTACHED_HELP, _is_kept
from fontlabapp.qt.help import set_help

from ..transform_studio.tabs import (
    Tab,
    _check,
    _combo,
    _dspin,
    _index,
    _number,
    _on,
)
from .checks import TABS, in_tab
from .model import Check, Option, plural
from .session import Row, _only_kept, _skipped, linked_preview

COLUMNS = ("Glyph", "Master", "Item", "Now", "After", "Note")
WHOLE_FONT_LABEL = "Whole font"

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
            if _is_kept(new):
                new, note = "", new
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
    COMPATIBLE_HELP = COMPATIBLE_HELP
    PREVIEW_HELP = "Lists the proposed fixes in the chosen masters and shows the first glyph without changing it."
    APPLY_HELP = (
        "Checks the listed glyphs again and fixes them in the chosen masters in one Undo step. "
        "Hinted layers are skipped unless you allow them."
    )

    def __init__(self, studio: Any) -> None:
        super().__init__(studio)
        set_help(
            self.table.filter_box,
            "Filter",
            "Shows rows matching your text. Filtering leaves the chosen glyphs and masters unchanged.",
        )

    def controls(self) -> None:
        self.checks: tuple[Check, ...] = in_tab(self.TAB)
        self.inputs: dict[str, dict[str, Any]] = {}
        self.option_rows: dict[str, Any] = {}
        top = self.line()
        self.check_box = _combo(
            self.widget, top, "Check", [c.title for c in self.checks]
        )
        self.check_box.currentIndexChanged.connect(lambda *args: self.check_changed())
        self.extra(top)
        for check in self.checks:
            row = self.line()
            self.inputs[check.key] = {
                option.key: self.option(row, option) for option in check.options
            }
            self.option_rows[check.key] = row.parentWidget()
        self.check_changed()
        self.bind_actions(self.widget)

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
            row.setVisible(key == check.key and bool(check.options))
        self.all_masters.setChecked(check.scope == "all")
        self.reset_options(check)

    def reset_options(self, check: Check) -> None:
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

    def redraw(self) -> None:
        """Highlight the issue of the shown glyph (and any planned ghost); never writes."""
        self.studio.ghost(self.rows, self.studio.shown)

    def bar_help(self) -> tuple[str, str, str] | None:
        return self.PREVIEW_HELP, "Apply Changes", self.APPLY_HELP


class ScanTab(CheckTab):
    """Run any check read-only; reports can cover the whole font.

    It has no safety options, so "Remove PostScript hints" is next to the check.
    """

    TAB = "Scan"

    def __init__(self, studio: Any) -> None:
        super().__init__(studio)
        set_help(
            self.master_input.view,
            "Masters",
            "Scan checks the highlighted master, or all of them with All masters. Choose a result to see that glyph and master.",
        )
        set_help(
            self.table.view,
            "Scan results",
            "Shows what the check found in each layer. Choose a row to see the glyph and any highlighted nodes.",
        )

    def scope(self, layout: Any) -> None:
        self.whole_font = _check(
            self.widget,
            layout,
            WHOLE_FONT_LABEL,
            False,
            help="Scan checks every glyph in the chosen masters. Remove PostScript hints still acts only on the named glyphs.",
        )

    def build_extras(self) -> None:
        pass

    def bar_help(self) -> None:
        return None

    def extra(self, layout: Any) -> None:
        self.add_remove_hints(layout)

    def reset_options(self, check: Check) -> None:
        self.whole_font.setChecked(check.whole_font)

    def bind_actions(self, page: Any) -> None:
        self.scan_button = QtGui.QPushButton("Scan", self.widget)
        self.scan_button.clicked.connect(lambda *args: self.guard(self.scan))
        set_help(
            self.scan_button,
            "Scan",
            "Lists problems in the chosen glyphs and masters, including hinted layers. Scanning leaves the font unchanged.",
        )
        self.studio.shell.set_actions(
            page, refresh=self.studio.reload, more=(self.scan_button,), primary=self.scan_button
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
    if kept := _only_kept(rows):
        return "Nothing to change. " + kept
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

    reviewed: Sequence[Row] | None = None

    def check_changed(self) -> None:
        super().check_changed()
        self.reviewed = None
        self.gate.setEnabled(self.targets.valid)

    def bind_actions(self, page: Any) -> None:
        self.studio.shell.set_actions(
            page,
            refresh=self.studio.reload,
            preview=lambda: self.guard(self.preview_fix),
            apply=lambda: self.guard(self.apply_fix),
            ready=self.gate.isEnabled,
        )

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
        self.gate.setEnabled(self.targets.valid and edits > 0)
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
        if _only_kept(self.rows):
            self.gate.setEnabled(False)
        if names:
            self.studio.show_glyph(names[0])
        return done


def _fix_tab(title: str) -> type:
    return type(
        f"{title}Tab", (FixTab,), {"TAB": title, "__doc__": f"The {title} fixes."}
    )


TAB_CLASSES = [("Scan", ScanTab), *[(title, _fix_tab(title)) for title in TABS[1:]]]
