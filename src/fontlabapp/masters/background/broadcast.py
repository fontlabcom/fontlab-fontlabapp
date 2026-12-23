# this_file: src/fontlabapp/masters/background/broadcast.py
# SPDX-License-Identifier: Apache-2.0
"""Copy whole selected contours to every writable glyph background.

After Pedro Arilla's Selection to all the backgrounds (Apache-2.0).
The Glyph window supplies selection. Apply needs the Font window for Undo.
"""

from dataclasses import dataclass, field
from time import monotonic
from typing import Any

from fontlabapp.contours.affine import from_qtransform
from fontlabapp.contours.copy import restore_shape
from fontlabapp.core import edit_guards, scripting
from fontlabapp.core.history import glyphs as history
from fontlabapp.masters.background import mask, outline
from fontlabapp.masters.background.model import skip_note
from fontlabapp.masters.layers import selection
from fontlabapp.masters.layers.writer import plural

TITLE = "Selection To All Backgrounds"
PLAN_SECONDS = 60.0
WRITE_SECONDS = 120.0
CHANGED = "The selection or the font changed. Refresh the preview first."
SELECT = "Open a glyph in a Glyph window and select whole contours."


class WrongWindow(ValueError):
    """Keep the preview so the user can switch windows and try again."""


@dataclass(frozen=True)
class Plan:
    """Compare values across editor and Font windows, never native wrappers."""

    package_id: int
    glyph_id: int
    glyph: str
    layer: str
    all_masters: bool
    source: tuple
    contours: int
    replaced: int
    skipped: tuple[str, ...]
    pieces: tuple = field(compare=False, repr=False)
    rows: tuple[outline.Row, ...] = field(repr=False)
    facts: history.AutoFacts = field(compare=False, repr=False)

    def summary(self) -> str:
        scope = "all masters" if self.all_masters else f"master '{self.rows[0].master}'"
        return (
            f"Copy {plural(self.contours, 'selected contour')} of '{self.glyph}' "
            f"to every editable glyph in {scope}.\n"
            f"Replace {plural(self.replaced, 'background')} and create "
            f"{len(self.rows) - self.replaced}."
            + ("\n" + skip_note(self.skipped) if self.skipped else "")
        )


def _selected(layer: Any, chosen: dict | None) -> tuple[tuple, tuple]:
    """The editor and package have different wrappers and selection bits."""
    if layer.isMaskLayer or layer.isService or mask.is_view(layer):
        raise ValueError("Select contours on a foreground layer.")
    pieces, source = [], []
    for index, shape in enumerate(layer.shapes):
        if shape.isComponent:
            continue
        contours = tuple(shape.contours)
        # selected_paths includes empty contours. This script explicitly excludes them.
        keep = (
            tuple(
                i
                for i, c in enumerate(contours)
                if (nodes := tuple(c.nodes())) and all(n.selected for n in nodes)
            )
            if chosen is None
            else chosen.get(index, ())
        )
        if not keep:
            continue
        if max(keep) >= len(contours):
            raise ValueError(CHANGED)
        geometry = tuple(
            (
                bool(contours[i].closed),
                tuple(
                    (float(n.x), float(n.y), str(n.type)) for n in contours[i].nodes()
                ),
            )
            for i in keep
        )
        pieces.append((shape, keep))
        source.append(
            (index, keep, len(contours), from_qtransform(shape.transform), geometry)
        )
    if not pieces:
        raise ValueError(
            "Make sure at least one contour is fully selected in the Glyph window."
        )
    return tuple(pieces), tuple(source)


def _plan(
    package: Any,
    glyph: Any,
    layer: Any,
    all_masters: bool,
    deadline: float,
    chosen: dict | None = None,
) -> Plan:
    pieces, source = _selected(layer, chosen)
    count = sum(len(keep) for _, keep in pieces)
    facts = history.scan_auto_facts(package)
    names = [str(record.name) for record in package.fgPackage.glyphs]
    survey = outline.survey(
        package,
        names,
        all_masters,
        True,
        facts,
        selection_count=count,
        deadline=deadline,
    )
    skipped = tuple(
        f"{row.glyph.name} ({row.master}) — {row.note}" for row in survey if row.note
    )
    rows = tuple(row for row in survey if not row.note)
    if not rows:
        raise ValueError(skip_note(skipped) or "No glyph backgrounds to replace.")
    replaced = sum(mask.find(row.layer) is not None for row in rows)
    return Plan(
        int(package.id),
        int(glyph.id),
        str(glyph.name),
        str(layer.name),
        all_masters,
        source,
        count,
        replaced,
        skipped,
        pieces,
        rows,
        facts,
    )


def _replan(previous: Plan, all_masters: bool, deadline: float) -> Plan:
    package = scripting.current_package(previous.package_id)
    if package is None:
        raise ValueError(CHANGED)
    glyph = package.findName(previous.glyph)
    if glyph is None or glyph.isNull or int(glyph.id) != previous.glyph_id:
        raise ValueError(CHANGED)
    layer = next((x for x in glyph.layers if str(x.name) == previous.layer), None)
    if layer is None:
        raise ValueError(CHANGED)
    chosen = {index: keep for index, keep, *_ in previous.source}
    return _plan(package, glyph, layer, all_masters, deadline, chosen)


def preview(previous: Plan | None = None, *, all_masters: bool = False) -> Plan:
    """Refresh a Glyph selection or re-read its contours from the Font window."""
    deadline = monotonic() + PLAN_SECONDS
    selected = selection.capture(deadline)
    if selected.context[2] != "editor":
        if previous is None:
            raise ValueError(SELECT)
        return _replan(previous, all_masters, deadline)
    if not selected.occurrences:
        raise ValueError(SELECT)
    first = selected.occurrences[0]
    return _plan(first.package, first.glyph, first.layer, all_masters, deadline)


def _clone(shape: Any, keep: tuple[int, ...]) -> Any:
    clone = outline.detached_clone(shape)
    for index, contour in reversed(list(enumerate(clone.contours))):
        if index not in keep:
            clone.removeContour(contour)
    restore_shape(shape, clone, indexes=keep)
    return clone


def replace_backgrounds(shown: Plan, *, disclosure: dict | None = None) -> str:
    """Require the Font window so Undo covers every changed glyph."""
    if scripting.current_package(shown.package_id) is None:
        raise ValueError(CHANGED)
    try:
        edit_guards.require_selection_window(shown.package_id)
    except ValueError as error:
        raise WrongWindow(
            "Switch to the Font window first. In a Glyph window, "
            "FontLab would undo only the shown glyph."
        ) from error
    current = _replan(shown, shown.all_masters, monotonic() + PLAN_SECONDS)
    if current != shown:
        raise ValueError(CHANGED)
    done = outline.write_masks(
        TITLE,
        current.rows,
        True,
        current.facts,
        lambda row: (_clone(shape, keep) for shape, keep in current.pieces),
        deadline=monotonic() + WRITE_SECONDS,
    )
    edit_guards.disclose(done, disclosure)
    if done.mismatches:
        raise history.unstored_error(done.mismatches, history.UNDO_HINT)
    text = f"Updated {plural(len(current.rows), 'background')}. Undo with Edit > Undo in the Font window."
    if current.skipped:
        text += " " + skip_note(current.skipped)
    return edit_guards.append_note(text, done)
