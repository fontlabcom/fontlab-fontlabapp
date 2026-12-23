# this_file: src/fontlabapp/studios/vertical_metrics/zones.py
# SPDX-License-Identifier: Apache-2.0
"""Zones tab: Alignment Zones (Metrics) and Suggest Zones From Overshoots (Guides).

Refresh captures every master's zones (``metrics.zones.native.capture``) into
one ``metrics.zones.model.Editor``. The zone table shows the staged zones of
the chosen master (Kind, Position, Width, Name; double-click to edit); "Add
top", "Add bottom", "Remove selected" and "Replace from o and O"
stage edits as in Alignment Zones, and edits of other masters are kept when
you switch. "Merge overshoots" measures H, O, x and o (outline
geometry, never the cached box, fl#8575) in the current or every master and
stages the original suggestions (``suggestions``/``merge``: replace the zone
of the same kind at the same position, else the one of the same name, else
add; a replaced zone keeps its name, tags and lock), listed with the zone
each one replaces. The pending list names every master with a change.

"Apply Changes" writes the staged plan of every changed master through the
original route-A writer (``metrics.zones.native``, ``commit_masters``) as ONE
``Vertical Metrics: set zones of <masters>`` Undo step. It refuses first when
H, O, x or o changed since the overshoot preview, then the writer refuses
row errors (``RowRefusal``), a call off the GUI thread or without the Font
window, and a font that changed since Refresh. Those refusals leave the font
and the stages as they were. Any other failure can leave masters partly
written: the tab locks until the app is reopened, as the originals did.
The serializer route (``zone_capture``/``zone_prepare``/``zone_write_plan``)
stays held (fl#8554) and is not used.
"""

from __future__ import (
    annotations,
)  # the verbatim annotations name lazily loaded classes

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from typing import TYPE_CHECKING, Any, NamedTuple

from PythonQt import QtGui

from fontlabapp.qt.help import set_help

from .._kerning import ERRORS, Tool
from .._kerning_ui import bar_button, button, combo, get, row
from . import _shared
from ._shared import MasterTable

RULES = (
    ("baseline", "H", "O", False),
    ("x-height", "x", "o", True),
    ("caps", "H", "O", True),
)
GLYPHS = ("H", "O", "x", "o")
LOCKED = "Zones may be partly written; check every master and reopen this tool."
CHANGED = "H, O, x or o changed since the preview; press Refresh."


class Suggestion(NamedTuple):
    """One measured zone: its name, kind, position and outward width."""

    name: str
    top: bool
    position: int
    width: int


# The checker sees stand-ins; at run time the names resolve to the reused backends,
# so the package imports no App internals.
if TYPE_CHECKING:

    class Zone(Any): ...

    class Zones(Any): ...

    class alignment_zones:  # noqa: N801 - the original's module name
        Extent = Any
        extent: Any

else:

    def Zone(*args: Any, **kwargs: Any) -> Any:  # noqa: N802 - the original's class name
        """``metrics.zones.data.Zone`` (through the backends, so the package imports no App internals)."""
        return _shared.backends().zone_data.Zone(*args, **kwargs)

    def Zones(*args: Any, **kwargs: Any) -> Any:  # noqa: N802 - the original's class name
        """``metrics.zones.data.Zones``."""
        return _shared.backends().zone_data.Zones(*args, **kwargs)


class Modules:
    """The verbatim Suggest functions read these module names; each resolves to the reused backend."""

    def __init__(self, attribute: str) -> None:
        self.attribute = attribute

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        return getattr(getattr(_shared.backends(), self.attribute), name)


if not TYPE_CHECKING:
    alignment_zones = Modules("zones")
outline_extent = Modules("extent")
zone_rows = Modules("zone_rows")


def overshoot_zone(flat: float, curved: float, top: bool) -> tuple[int, int]:
    """Return ``(position, width)``: the flat edge and the overshoot beyond it."""
    width = curved - flat if top else flat - curved
    return round(flat), max(0, round(width))


def suggestions(extents: Mapping[str, alignment_zones.Extent]) -> list[Suggestion]:
    """Return the zones that the extents of H, O, x and o support, in rule order.

    ``extents`` maps a glyph name to its ``(bottom, top)`` or ``None``. A rule
    whose flat or round glyph is ``None`` or absent gives no zone.
    """
    found = []
    for name, flat, curved, top in RULES:
        pair = extents.get(flat), extents.get(curved)
        if None in pair:
            continue
        edge = 1 if top else 0
        position, width = overshoot_zone(pair[0][edge], pair[1][edge], top)
        found.append(Suggestion(name, top, position, width))
    return found


def missing(extents: Mapping[str, alignment_zones.Extent]) -> list[str]:
    """Return the rule names that ``suggestions`` skips for ``extents``."""
    return [
        name
        for name, flat, curved, _top in RULES
        if extents.get(flat) is None or extents.get(curved) is None
    ]


def _at(position: int) -> Callable[[Zone], bool]:
    """Return a test for a zone whose rounded position is ``position``."""
    return lambda zone: round(zone.position) == position


def _named(name: str) -> Callable[[Zone], bool]:
    """Return a test for a zone called ``name``."""
    return lambda zone: zone.name == name


def merge(
    zones: Zones, proposed: Sequence[Suggestion]
) -> tuple[Zones, list[Zone | None]]:
    """Return ``zones`` with ``proposed`` merged in, and the zone each one replaced.

    A suggestion replaces the zone of its kind at the same position, else the
    one with the same name, else it is added. A replaced zone keeps its name
    and, so, its source identity (tags and lock). A zone is replaced once.
    """
    kinds = {True: list(zones.top), False: list(zones.bottom)}
    replaced: list[Zone | None] = []
    for item in proposed:
        pool = kinds[item.top]
        old = next(
            (
                z
                for test in (_at(item.position), _named(item.name))
                for z in pool
                if test(z)
            ),
            None,
        )
        new = Zone(item.position, item.width, item.name)
        if old is not None:
            pool.remove(old)
            new = replace(new, name=old.name or item.name)
            if new.name == old.name:
                new = replace(new, origin=old.origin)
        pool.append(new)
        replaced.append(old)
    return Zones(tuple(kinds[True]), tuple(kinds[False])), replaced


def measure(
    package: Any, master: str, unreadable: dict[str, str] | None = None
) -> dict[str, alignment_zones.Extent]:
    """Return the vertical extent of each of ``GLYPHS`` in ``master``; reads only.

    The extent comes from the outline nodes, not from FontLab's cached
    ``boundingBox``, which can be stale after a node move (fl#8575). A glyph
    whose outline cannot be read gets ``None``; its reason goes into
    ``unreadable`` (glyph name to message) when that dict is given.
    """
    found = {}
    for name in GLYPHS:
        glyph = package.findName(name)
        absent = glyph is None or getattr(glyph, "isNull", False)
        layer = None if absent else glyph.findLayer(master)
        if layer is None or layer.isNull:
            found[name] = None
            continue
        try:
            span = outline_extent.vertical_extent(layer)
        except ValueError as error:
            found[name] = None
            if unreadable is not None:
                unreadable[name] = str(error)
            continue
        found[name] = (
            None if span is None else alignment_zones.extent(span[0], span[1] - span[0])
        )
    return found


def stage(editor: Any, master: str, zones: Zones) -> Any:
    """Return ``editor`` with ``zones`` staged for ``master``."""
    return editor.stage(master, zone_rows.rows(zones), origins=zone_rows.origins(zones))


def preview_row(master: str, item: Suggestion, old: Zone | None) -> list:
    """Return one table row: master, zone, position, signed width and the replaced zone."""
    width = f"+{item.width}" if item.top else f"-{item.width}"
    if old is None:
        return [master, item.name, item.position, width, "nothing: added"]
    label = old.name or "no name"
    return [
        master,
        item.name,
        item.position,
        width,
        f"{label} at {round(old.position)}, width {round(old.width)}",
    ]


def unchanged(error: ValueError, found: Any) -> bool:
    """True for an Apply refusal that left the font as it was (``metrics.zones.ui._unchanged``)."""
    history = found.font_history
    if isinstance(error, (found.zone_native.RowRefusal, history.RolledBackError)):
        return True
    return type(error) is ValueError and str(error) in (
        history.THREAD_TEXT,
        history.WINDOW_TEXT,
    )


class ZonesPanel(_shared.EditPanel):
    """Alignment Zones with Suggest Zones From Overshoots."""

    def __init__(self, tool: Tool) -> None:
        super().__init__(tool)
        self.master = combo(self.widget, [], _shared.keep(self, self.choose))
        row(
            self.widget,
            self.page.inputs,
            "Master",
            self.master,
            "Shows this master’s zones. Switching masters keeps your edits. "
            "Apply changes every edited master in one Undo step.",
        )
        self.grid = MasterTable(self.widget, self.layout, ["Kind", "Position", "Width", "Name"],
                                editable=(0, 1, 2, 3), changed=_shared.keep(self, self.store))  # fmt: skip
        set_help(
            self.grid.view,
            "Alignment zones",
            "Double-click to edit Top or Bottom, position, width or name. "
            "Position and width round to whole font units. Width extends up for Top and down for Bottom.",
        )
        edits = QtGui.QHBoxLayout()
        self.layout.addLayout(edits)
        button(
            self.widget,
            edits,
            "Add top",
            _shared.keep(self, lambda: self.add("Top")),
            "Adds a 12-unit zone starting at the displayed master’s x-height. Edit its position or width in the table.",
        )
        button(
            self.widget,
            edits,
            "Add bottom",
            _shared.keep(self, lambda: self.add("Bottom")),
            "Adds a zone from the baseline down 12 font units in the displayed master.",
        )
        self.remove_button = button(
            self.widget,
            edits,
            "Remove selected",
            _shared.keep(self, self.remove),
            "Removes the selected zones from the displayed master’s list. The font changes only on Apply.",
        )
        button(
            self.widget,
            edits,
            "Replace from o and O",
            _shared.keep(self, self.suggest),
            "Replaces all zones in the displayed master’s list using the bounds of o and O. "
            "Only overshoots beyond the baseline, x-height or cap height produce zones.",
        )
        edits.addStretch(1)
        self.scope = combo(
            self.widget,
            ["Current master", "All masters"],
            self.contain(self.discard_merge),
        )
        row(
            self.widget,
            self.page.inputs,
            "Measure",
            self.scope,
            "Measure the master active in the font at the last refresh, or all masters. "
            "Changing scope discards measured suggestions and keeps manual edits.",
        )
        self.page.inputs.addStretch(1)
        merge = bar_button(
            self.widget,
            "Merge overshoots",
            _shared.keep(self, self.overshoots),
            "Measures H and O for baseline and cap zones, x and o for x-height. "
            "Replaces zones of the same kind at the same position or with the same name. "
            "Other zones stay in place.",
        )
        self.suggested = MasterTable(
            self.widget,
            self.layout,
            ["Master", "Zone", "Position", "Width", "Replaces"],
        )

        set_help(
            self.suggested.view,
            "Measured overshoots",
            "Shows which zones the last measurement added or replaced in each master. "
            "Widths in font units are positive above the line and negative below.",
        )
        self.extra_buttons = (merge,)
        self.actions(
            "Discards zone edits and suggestions for all masters and reads their zones from the font."
        )
        self.editor: Any = None
        self.current = ""
        self.measured: dict[str, dict] = {}
        self.replacements: dict[str, list[tuple[bool, Zone, Zone | None]]] = {}
        self.invalid = False
        self.locked = False

    # Reading -------------------------------------------------------------------
    def dirty(self) -> bool:
        return self.invalid or bool(self.editor and self.editor.pending())

    def revertible(self) -> bool:
        return self.dirty() or bool(self.measured)

    def clear(self) -> None:
        self.editor, self.measured = None, {}
        self.invalid = False
        self.replacements.clear()
        self.grid.set_rows([])
        self.suggested.set_rows([])
        self.can_apply = False
        self.status.setText("")

    def refresh(self) -> None:
        self.clear()
        if self.locked:
            raise ValueError(LOCKED)
        tool = self.tool
        if tool.package is None:
            self.subtitle.setText("Open a font first.")
            self.clear()
            self.status.setText("")
            return
        found = _shared.backends()
        snapshot = found.zone_native.capture(tool.package.id)
        self.editor = found.zones.Editor(snapshot)
        names = [m.name for m in snapshot.masters]
        self.current = (
            self.current if self.current in names else snapshot.current_master
        )
        self.master.blockSignals(True)
        self.master.clear()
        for name in names:
            self.master.addItem(name)
        self.master.setCurrentIndex(names.index(self.current))
        self.master.blockSignals(False)
        self.subtitle.setText("Apply changes all edited masters in one Undo step.")
        self.fill()

    def fill(self) -> None:
        rows = self.editor.rows(self.current)
        # Staging sorts zones by position, but the grid retains its original row IDs.
        self.origins = self.editor.origins(self.current)
        self.grid.set_rows([tuple(f"{v:g}" if isinstance(v, float | int) else v for v in r) for r in rows],
                           keys=[self.current] * len(rows))  # fmt: skip
        self.show_status()

    def show_status(self) -> None:
        self.invalid = False
        self.scope.setEnabled(True)
        pending = self.editor.pending() if self.editor is not None else ()
        count = len(self.editor.rows(self.current)) if self.editor is not None else 0
        note = " · unsaved: " + ", ".join(pending) if pending else ""
        self.status.setText(f"{self.current}: {_shared.plural(count, 'zone')}{note}")
        self.can_apply = bool(pending)
        self.remove_button.setEnabled(count > 0)

    def require(self) -> Any:
        if self.locked:
            raise ValueError(LOCKED)
        if self.editor is None:
            raise ValueError("Open a font first.")
        return self.editor

    # Staging (Alignment Zones) ---------------------------------------------------
    def texts(self) -> tuple[tuple[str, ...], ...]:
        return tuple(
            tuple(self.grid.cell(r, c) for c in range(4))
            for r in range(self.grid.count())
        )

    def store(self, remove: tuple[int, ...] = ()) -> None:
        """Stage the edited table; an invalid cell refuses and keeps the previous stage."""
        editor = self.require()
        try:
            self.editor = editor.stage(
                self.current,
                (row for i, row in enumerate(self.texts()) if i not in remove),
                origins=(
                    origin for i, origin in enumerate(self.origins) if i not in remove
                ),
            )
        except ValueError:
            self.invalid = True
            self.scope.setEnabled(False)
            self.can_apply = False
            raise
        self.show_status()

    def require_valid(self) -> None:
        """Refuse to refill the table while it holds edits that could not be staged."""
        if not self.invalid:
            return
        for number, cells in enumerate(self.texts()):
            for title, text in zip(("Position", "Width"), cells[1:3], strict=True):
                try:
                    zone_rows.number(text)
                except ValueError:
                    zone = cells[3] or f"zone {number + 1}"
                    raise ValueError(
                        f'Correct {title} "{text}" of {zone} first.'
                    ) from None
        raise ValueError("Correct the zone table first.")

    def choose(self) -> None:
        self.require()
        try:
            self.require_valid()
        except ValueError:
            self.master.blockSignals(True)
            self.master.setCurrentIndex(self.master.findText(self.current))
            self.master.blockSignals(False)
            raise
        self.current = get(self.master.currentText)
        self.fill()

    def add(self, kind: str) -> None:
        editor = self.require()
        self.require_valid()
        self.editor = editor.add(self.current, kind)
        self.fill()

    def remove(self) -> None:
        self.store(tuple(self.grid.selected()))
        self.fill()

    def suggest(self) -> None:
        """Alignment Zones' "Suggest from o / O": the native bounds of o and O in this master."""
        editor = self.require()
        lower, upper = _shared.backends().zone_native.bounds(
            editor.snapshot, self.current
        )
        self.editor = editor.suggest(self.current, lower, upper)
        self.replacements.pop(self.current, None)
        self.measured.pop(self.current, None)
        self.fill()
        self.tool.say(f"Replaced the zones of {self.current} from o and O.")

    # Suggest Zones From Overshoots ---------------------------------------------------
    def discard_merge(self) -> None:
        """Undo only untouched suggestions, retaining manual edits on either side of a merge."""
        if not self.suggested.count() and not self.measured:
            return
        editor = self.require()
        for master, replacements in self.replacements.items():
            zones = editor.zones(master)
            kinds = {True: list(zones.top), False: list(zones.bottom)}
            for top, new, old in reversed(replacements):
                pool = kinds[top]
                if new in pool:
                    pool.remove(new)
                    if old is not None:
                        pool.append(old)
            editor = stage(
                editor, master, Zones(tuple(kinds[True]), tuple(kinds[False]))
            )
        self.editor = editor
        self.replacements.clear()
        self.measured.clear()
        self.suggested.set_rows([])
        self.fill()
        self.tool.say("Measured suggestions cleared. Manual edits kept.")

    def chosen_masters(self) -> list[str]:
        editor = self.require()
        if get(self.scope.currentIndex):
            return [master.name for master in editor.snapshot.masters]
        return [editor.snapshot.current_master]

    def overshoots(self) -> None:
        """Measure the four glyphs and stage the merged suggestions; list each with the zone it replaces."""
        self.require_valid()
        self.discard_merge()
        editor = self.require()
        rows, skipped, measured = [], [], {}
        replacements = {}
        for master in self.chosen_masters():
            unreadable: dict[str, str] = {}
            extents = measure(self.tool.package, master, unreadable)
            measured[master] = extents
            skipped += [
                f"{name} in {master} ({reason})" for name, reason in unreadable.items()
            ]
            zones = editor.zones(master)
            replacements[master] = []
            for item in suggestions(extents):
                zones, (old,) = merge(zones, [item])
                new = (zones.top if item.top else zones.bottom)[-1]
                replacements[master].append((item.top, new, old))
                rows.append(preview_row(master, item, old))
            editor = stage(editor, master, zones)
            skipped += [f"{name} in {master}" for name in missing(extents)]
        self.editor = editor
        self.measured = measured
        self.replacements = replacements
        self.suggested.set_rows([tuple(r) for r in rows])
        self.fill()
        note = f" · not measured: {', '.join(skipped)}" if skipped else ""
        same = "" if editor.pending() or not rows else " · the zones already match"
        self.tool.say(f"{_shared.plural(len(rows), 'suggested zone')}{same}{note}")

    # Writing ---------------------------------------------------------------------
    def apply(self) -> None:
        editor = self.require()
        package = self.tool.package
        if any(measure(package, m) != e for m, e in self.measured.items()):
            self.discard_merge()
            raise ValueError(CHANGED)
        changes = editor.plan()
        if not changes:
            raise ValueError("Nothing to change.")
        found = _shared.backends()
        title = _shared.label("set zones", [c.master for c in changes])
        backend = found.zone_native.backend(package.id, title=title)
        try:
            after = backend.apply(editor.snapshot, changes)
        except ValueError as error:
            if type(error) is ValueError and str(error) == getattr(
                found.zone_native, "STALE_TEXT", None
            ):
                self.discard_merge()
                self.can_apply = False
                action = (
                    "Revert the draft to reload." if self.dirty() else "Press Refresh."
                )
                raise ValueError(
                    f"The font, its masters or its zones changed. {action}"
                ) from error
            if not unchanged(error, found):
                self.locked = True
            raise
        except BaseException:  # PartialWriteError, a read-back gap, an interrupt
            self.locked = True
            raise
        try:
            found.zone_editor.check_result(editor.snapshot, changes, after)
        except Exception:
            self.locked = True
            raise
        zones = sum(len(c.after.top) + len(c.after.bottom) for c in changes)
        success = f"Wrote {_shared.plural(zones, 'zone')} in {_shared.plural(len(changes), 'master')}"
        self.clear()
        # Panel reloads normally report read failures through Tool.say.
        self.tool.say(success)
        try:
            self.tool.reload()
        except ERRORS as error:
            warning = str(error)
        else:
            warning = self.tool.status if self.tool.status != success else ""
        # The reload wrote the count of the tab; end with what was done.
        self.tool.say(f"{success} · Refresh failed. {warning}" if warning else success)


__all__ = ["GLYPHS", "RULES", "Suggestion", "ZonesPanel", "measure", "merge", "missing", "overshoot_zone",
           "preview_row", "stage", "suggestions"]  # fmt: skip
