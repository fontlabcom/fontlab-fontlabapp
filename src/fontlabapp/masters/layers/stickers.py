# this_file: src/fontlabapp/masters/layers/stickers.py
# SPDX-License-Identifier: Apache-2.0
"""Sticker-only preview and removal for the Start From Scratch checklist.

The caller supplies the chosen glyph names, displays the rows and confirms
whole-font edits before passing the displayed preview to remove().
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

import fontlabapp.core.history.glyphs as history
import fontlabapp.masters.background.mask as masks
from fontlabapp import _native
from fontlabapp.core import scripting


def is_sticker(shape: Any) -> bool:
    """Whether ``shape`` is a sticker; ``shapeType`` can be the enum name or its number.

    FontLab 9.2 returns the text ``"ShapeSticker"``. A number is compared with
    ``fontlab.ShapeType``. Scriptmix's Start From Scratch uses this check too.
    """
    kind = shape.shapeType
    if isinstance(kind, str):
        return kind.strip() == "ShapeSticker"
    for name, number in _native("fontlab").ShapeType.items():
        if str(name).strip() == "ShapeSticker":
            return kind == number
    raise ValueError("FontLab does not expose the ShapeSticker enum.")


@dataclass(frozen=True)
class Row:
    """One sticker-bearing layer. An embedded mask shares its owner's ID."""

    glyph: str
    glyph_id: int
    layer: str
    layer_id: int
    embedded: bool
    stickers: tuple[int, ...]
    note: str

    @property
    def cells(self) -> tuple[str, str, str, str]:
        """Display a layer's count even when its stickers must stay."""
        label = self.layer + (" (background)" if self.embedded else "")
        return self.glyph, label, str(len(self.stickers)), self.note or "Delete"


@dataclass(frozen=True)
class Preview:
    """Keep only values across the confirmation dialog, never native wrappers."""

    package_id: int
    names: tuple[str, ...] | None
    masters_only: bool
    rows: tuple[Row, ...]


def _layers(glyph: Any, masters: set[str] | None) -> Iterator[tuple[Any, str]]:
    """Include separate, embedded and unassociated layers in all-layers mode."""
    protected = set()
    if masters is None:
        for owner in glyph.layers:
            if owner.isLocked and (mask := masks.separate(owner)) is not None:
                protected.add(int(mask.id))
    for layer in glyph.layers:
        if masters is not None and (
            layer.isMaskLayer or str(layer.name) not in masters
        ):
            continue
        note = "locked layer" if layer.isLocked else ""
        if int(layer.id) in protected:
            note = "locked background owner"
        yield layer, note
        if masters is None and (view := masks.embedded(layer)) is not None:
            yield view, note


def _scan(
    package: Any, names: tuple[str, ...] | None, masters_only: bool
) -> tuple[Preview, history.AutoFacts, dict[Row, tuple[Any, Any, list[Any]]]]:
    facts = history.scan_auto_facts(package)
    masters = set(package.masters) if masters_only else None
    targets = {}
    scope = (
        names if names is not None else (str(g.name) for g in package.fgPackage.glyphs)
    )
    for name in scope:
        glyph = package.findName(name)
        if glyph is None or glyph.isNull:
            raise ValueError(f"{name} changed. Preview again.")
        reason = history.refusal(facts, name, "metadata")
        for layer, note in _layers(glyph, masters):
            shapes = [s for s in layer.shapes if is_sticker(s)]
            if shapes:
                row = Row(
                    name,
                    int(glyph.id),
                    str(layer.name),
                    int(layer.id),
                    masks.is_view(layer),
                    tuple(int(s.id) for s in shapes),
                    note or reason,
                )
                targets[row] = glyph, layer, shapes
    plan = Preview(int(package.id), names, masters_only, tuple(targets))
    return plan, facts, targets


def preview(package: Any, names: Iterable[str] | None, masters_only: bool) -> Preview:
    """Read the requested glyphs. Explicit None means the entire font."""
    selected = None if names is None else tuple(dict.fromkeys(names))
    return _scan(package, selected, masters_only)[0]


def remove(plan: Preview) -> dict[str, Any]:
    """Recheck the displayed plan, remove only stickers and verify after notify."""
    package = scripting.current_package(plan.package_id)
    if package is None:
        raise ValueError("The font changed. Preview again.")
    current, facts, targets = _scan(package, plan.names, plan.masters_only)
    if current != plan:
        raise ValueError("The layer stickers changed. Preview again.")
    ready = {row: target for row, target in targets.items() if not row.note}
    if not ready:
        return {"pending_updates": (), "pending_note": "", "stickers": 0, "layers": 0}

    glyphs = {}
    owners = {}
    retained = []
    expected: dict[str, dict[Row, list[int]]] = {}
    for row, (glyph, layer, shapes) in ready.items():
        glyphs[row.glyph] = glyph
        owners[row.glyph, row.layer_id] = masks.owner(layer)
        for shape in shapes:
            retained.extend((shape, shape.shapeData))
        ids = set(row.stickers)
        expected.setdefault(row.glyph, {})[row] = [
            int(s.id) for s in layer.shapes if int(s.id) not in ids
        ]

    def mutate() -> None:
        for _, layer, shapes in ready.values():
            for shape in shapes:
                layer.removeShape(shape)
        for owner in owners.values():
            owner.changed()

    def read_back() -> list[str]:
        missed = []
        for name, rows in expected.items():
            glyph = package.findName(name)
            layers = {int(layer.id): layer for layer in glyph.layers}
            for row, survivors in rows.items():
                owner = layers[row.layer_id]
                layer = masks.embedded(owner) if row.embedded else owner
                actual = [] if layer is None else [int(s.id) for s in layer.shapes]
                if int(glyph.id) != row.glyph_id or actual != survivors:
                    missed.append(f"{name}/{row.layer}")
        return missed

    result = history.commit(
        "Delete Stickers",
        list(owners.values()),
        list(glyphs.values()),
        mutate,
        operation="metadata",
        facts=facts,
        retain=retained,
        read_back=read_back,
    )
    if result.mismatches:
        raise history.unstored_error(result.mismatches, history.UNDO_HINT)
    return {
        "pending_updates": result.pending_updates,
        "pending_note": result.pending_note,
        "stickers": sum(len(row.stickers) for row in ready),
        "layers": len(ready),
    }


__all__ = ["Preview", "Row", "is_sticker", "preview", "remove"]
