# this_file: src/fontlabapp/core/history/_dependents.py
# SPDX-License-Identifier: Apache-2.0
"""Find the glyphs that must share an Undo step because FontLab shifts them too.

When a linked left sidebearing moves a glyph, FontLab moves its components in
all other glyphs the opposite way (``metriccalculator.cpp``,
``adjustComponentsPosition``). It does that before it records the step, but it
records only the notified objects (``flhistorycontroller.cpp``,
``_create_hist_for_objects``). Undo then restores the base directly, so the
opposite shift never comes and the other glyphs stay wrong. Measured on
9.2.9835, also with FontLab's own Flip Horizontal (Issue 280, T57).
``fontlabapp.core.history.glyphs.commit`` adds these glyphs to its step.
"""

import re
from collections.abc import Iterable, Sequence
from typing import Any

from fontlabapp.core.linked_metrics import _matrix, formulas

#: Glyph names in a formula, also ``.notdef``; the second form keeps a hyphen in the name.
_WORD = re.compile(r"(?:\.(?=[^\W\d]))?[^\W\d][\w.]*")
_HYPHENATED = re.compile(r"(?:\.(?=[^\W\d]))?[^\W\d][\w.-]*")
#: Recorded placements to remember per layer.
_KEPT_STATES = 8
#: ``{package id: {layer id: {history number: placement}}}`` of the steps that ``commit`` recorded.
_recorded: dict[Any, dict[Any, dict[int, tuple]]] = {}


class _Master:
    """Layers, components and links of one master, each glyph read once."""

    def __init__(self, package: Any, master: str) -> None:
        self.package, self.master = package, master
        self._rows: dict[str, tuple] = {}

    def row(self, name: str) -> tuple[Any, Any, frozenset[str], bool, frozenset[str]]:
        """``(glyph, layer, component bases, linked on the left, words in the links)``.

        An automatic layer keeps its bases and links for the walk, but its glyph
        and layer are ``None``: it must never get a record.
        """
        if name not in self._rows:
            glyph = self.package.findName(name)
            missing = glyph is None or getattr(glyph, "isNull", False)
            layers = [
                x for x in (() if missing else glyph.layers)
                if str(x.name) == self.master and not getattr(x, "isMaskLayer", False)
            ]  # fmt: skip
            layer = min(layers, key=lambda x: bool(getattr(x, "autoLayer", False)), default=None)
            if layer is None:
                self._rows[name] = None, None, frozenset(), False, frozenset()
            else:
                left, right, width = formulas(layer, keep_slots=True) or ("", "", "")
                text = f"{left} {right} {width}"
                auto = getattr(layer, "autoLayer", False)
                self._rows[name] = (
                    None if auto else glyph,
                    None if auto else layer,
                    frozenset(str(s.shapeData.componentGlyph) for s in layer.shapes if s.isComponent),
                    # A locked width also moves the left side (applyNewData, case RSB).
                    bool(left or width),
                    frozenset(_WORD.findall(text) + _HYPHENATED.findall(text)),
                )
        return self._rows[name]

    def follows(self, name: str, edited: set[str]) -> bool:
        """Whether the links of ``name`` lead to an edited glyph, also through components."""
        todo, seen = [name], set()
        while todo:
            name = todo.pop()
            if name in seen:
                continue
            seen.add(name)
            _, _, bases, _, words = self.row(name)
            reach = bases | words
            if reach & edited:
                return True
            todo += reach
        return False


def dependents(layers: Sequence[Any], glyphs: Sequence[Any], facts: Any) -> list[tuple[Any, Any]]:
    """Return ``(glyph, layer)`` for the other glyphs that belong in the step.

    A glyph in the step whose left side is linked brings its component users.
    A base of a glyph in the step comes too when its links follow an edited
    glyph, because Undo shifts it back by itself. Glyphs that own auto layers
    are left out: FontLab rebuilds those.
    """
    package = getattr(glyphs[0], "package", None) if glyphs else None
    if package is None or not callable(getattr(package, "findName", None)):
        return []
    edited = {str(glyph.name) for glyph in glyphs}
    found = []
    for master in dict.fromkeys(str(layer.name) for layer in layers):
        source = _Master(package, master)
        step, todo = set(edited), list(edited)
        while todo:
            name = todo.pop()
            _, _, bases, linked, _ = source.row(name)
            more = {b for b in bases - step if source.row(b)[3] and source.follows(b, edited)}
            if linked:
                more |= {u for u in facts.users.get(name, ()) if name in source.row(u)[2]}
            for other in more - step - facts.autos:
                step.add(other)
                todo.append(other)
        rows = (source.row(name)[:2] for name in sorted(step - edited))
        found += [row for row in rows if row[1] is not None]
    return found


def _placement(layer: Any) -> tuple:
    """What a sidebearing shift changes: advance, element placement, one node, anchors."""
    shapes = []
    for shape in layer.shapes:
        node = None
        for contour in () if shape.isComponent else shape.contours:
            nodes = contour.nodes() if callable(contour.nodes) else contour.nodes
            node = next(((n.x, n.y) for n in nodes), None)
            break
        shapes.append((_matrix(shape), node))
    pins = tuple((pin.point.x(), pin.point.y()) for pin in layer.anchors)
    return float(layer.advanceWidth), tuple(shapes), pins


def with_history(layers: Iterable[Any]) -> list[Any]:
    """The layers that have records already. Call it before ``checkInitHistoryState``."""
    return [layer for layer in layers if getattr(layer, "hasHistoryStates", False)]


def unrecorded(package: Any, layers: Iterable[Any]) -> list[Any]:
    """The layers whose present placement is not known to be in their current record.

    Only ``commit`` fills the memory. After an edit by FontLab itself or by a
    tool with its own notification the answer is "not known", also when the
    record is right. The next step then starts with one more "Before" step.
    """
    known = _recorded.get(package.id, {})
    return [
        layer for layer in layers
        if known.get(layer.id, {}).get(layer.currentHistoryState()) != _placement(layer)
    ]  # fmt: skip


def remember(layers: Iterable[Any], glyphs: Sequence[Any], native: Any) -> None:
    """Note the placement that FontLab holds for the current record of each layer.

    Skip layers that their glyph no longer has. This memory only saves a "Before"
    step, so a failed read forgets the layer and never fails the edit.
    """
    try:
        package = glyphs[0].package.id
        present = {layer.id for glyph in glyphs for layer in glyph.layers}
    except Exception:  # noqa: BLE001 - see above
        return
    if package not in _recorded:
        _drop_closed(native)
    known = _recorded.setdefault(package, {})
    for layer in layers:
        key = None
        try:
            key = layer.id
            if key not in present:
                continue
            number, placement = layer.currentHistoryState(), _placement(layer)
        except Exception:  # noqa: BLE001 - see above
            known.pop(key, None)
            continue
        states = known.setdefault(key, {})
        states.pop(number, None)
        states[number] = placement
        while len(states) > _KEPT_STATES:
            del states[next(iter(states))]


def _drop_closed(native: Any) -> None:
    """Forget the fonts that are no longer open."""
    try:
        opened = {native.flPackage(item).id for item in native.flWorkspace.instance().packages()}
    except Exception:  # noqa: BLE001 - no readable workspace: keep the memory
        return
    for package in _recorded.keys() - opened:
        del _recorded[package]
