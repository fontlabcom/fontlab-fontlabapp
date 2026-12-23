# this_file: src/fontlabapp/masters/background/transform.py
# SPDX-License-Identifier: Apache-2.0
"""Preview and transform each selected background once, including components."""

from dataclasses import dataclass
from time import monotonic
from typing import Any

import fontlabapp.core.history.glyphs as history
import fontlabapp.masters.background.mask as masks
import fontlabapp.masters.layers.selection as layers
from fontlabapp.contours.affine import IDENTITY, Affine, from_qtransform
from fontlabapp.contours.transform.model import (
    ORIGIN_NEAR,
    TransformEditor,
    layer_outline,
    mapped,
    transform_changes,
)
from fontlabapp.core.edit_guards import append_note
from fontlabapp.masters.layers.writer import Work, apply_work, plural

from .model import numeric
from .outline import refusal
from .selection import background_layer


@dataclass(frozen=True)
class Plan:
    """Compare selected slots and mask geometry again before opening history."""

    action: str
    text: str
    selection: layers.LayerSelection
    targets: tuple[str, ...]
    skipped: tuple[str, ...]
    geometry: tuple["_Geometry", ...]

    def summary(self) -> str:
        unit = "%" if self.action == "Scale" else " units"
        return "\n".join(
            (
                f"{self.action} {self.text}{unit} · {plural(len(self.targets), 'background')}",
                *self.targets,
                *(f"Skipped {name}" for name in self.skipped),
            )
        )


def _matrix(action: str, text: str) -> Affine:
    value = numeric(text.replace(",", "."))
    if action == "Scale":
        factor = value / 100
        if factor <= 0:
            raise ValueError("The scale must be above 0%.")
        return factor, 0, 0, factor, 0, 0
    if action == "Shift":
        return 1, 0, 0, 1, value, 0
    raise ValueError("Choose Scale or Shift.")


@dataclass(frozen=True)
class _Geometry:
    layer_id: int
    mask_id: int
    embedded: bool
    shapes: tuple
    outline: list
    anchors: tuple


def _geometry(layer: Any, mask: Any) -> _Geometry:
    shapes = tuple((s.id, from_qtransform(s.transform)) for s in mask.shapes)
    anchors = tuple((a.id, a.point.x(), a.point.y()) for a in masks.own_anchors(mask))
    return _Geometry(
        layer.id, mask.id, masks.is_view(mask), shapes, layer_outline(mask), anchors
    )


class _Editor(TransformEditor):
    """Check all stored nodes as well as the editor's matrix and anchor probes."""

    def __init__(self, plan: Plan) -> None:
        self.plan = plan
        self.items = {i.layer_id: i for i in plan.selection.occurrences}

    def check(self, prepared: list) -> list[str]:
        missed = super().check(prepared)
        matrix = _matrix(self.plan.action, self.plan.text)
        for name, old in zip(self.plan.targets, self.plan.geometry, strict=True):
            mask = masks.find(self.items[old.layer_id].layer)
            if (
                mask is None
                or mask.id != old.mask_id
                or masks.is_view(mask) != old.embedded
                or tuple(s.id for s in mask.shapes) != tuple(s[0] for s in old.shapes)
                or tuple(a.id for a in masks.own_anchors(mask))
                != tuple(a[0] for a in old.anchors)
            ):
                missed.append(name)
                continue
            actual = layer_outline(mask)
            expected = mapped(old.outline, matrix)
            if list(map(len, actual)) != list(map(len, expected)) or any(
                on != wanted or abs(x - a) > ORIGIN_NEAR or abs(y - b) > ORIGIN_NEAR
                for path, target in zip(actual, expected, strict=True)
                for (x, y, on), (a, b, wanted) in zip(path, target, strict=True)
            ):
                missed.append(name)
        return missed

    def result(self) -> str:
        """Count exact differences after notification, even when checks allow rounding."""
        changed, unchanged = [], []
        for name, old in zip(self.plan.targets, self.plan.geometry, strict=True):
            item = self.items[old.layer_id]
            mask = masks.find(item.layer)
            if mask is None or mask.id != old.mask_id:
                raise history.unstored_error([name])
            if _geometry(item.layer, mask) == old:
                unchanged.append(name)
            else:
                changed.append(item.glyph_id)
        if not changed:
            return "Nothing changed."
        count = plural(len(changed), "background")
        message = f"Changed {count} in {plural(len(set(changed)), 'glyph')}."
        if unchanged:
            message += " Unchanged: " + ", ".join(unchanged)
        return message


def _capture(action: str, text: str) -> tuple[Plan, Work, history.AutoFacts]:
    selected = layers._capture(monotonic() + 2, background_layer)
    if not selected.occurrences:
        raise ValueError("Select a glyph with a background first.")
    matrix = _matrix(action, text)
    if matrix == IDENTITY:
        raise ValueError("Enter a scale other than 100% or a shift other than zero.")
    facts = history.scan_auto_facts(selected.occurrences[0].package)
    work: Work = []
    skipped = [f"{name} — no displayed layer" for name in selected.skipped]
    targets, geometry, seen = [], [], set()
    for item in selected.occurrences:
        layer = item.layer
        label = f"{item.glyph_name} ({item.layer_name})"
        if layer.isMaskLayer or layer.isService or masks.is_view(layer):
            skipped.append(f"{label} — select a foreground layer")
            continue
        mask = masks.find(layer)
        reason = refusal(layer, mask) or history.refusal(
            facts, item.glyph_name, "geometry"
        )
        if reason or mask is None:
            skipped.append(f"{label} — {reason or 'no background'}")
            continue
        if mask.id in seen:
            continue
        seen.add(mask.id)
        foreground = {s.id for s in layer.shapes}
        if any(s.id in foreground for s in mask.shapes):
            skipped.append(f"{label} — an element also belongs to the foreground")
            continue
        changes = transform_changes(mask, matrix, not masks.is_view(mask), text)
        problem = next((row.problem for row in changes if row.problem), "")
        if problem or not changes:
            reason = (
                "an anchor would move to the origin and prevent Redo"
                if problem
                else "empty background"
            )
            skipped.append(f"{label} — {reason}")
            continue
        targets.append(label)
        geometry.append(_geometry(layer, mask))
        # History and update need the real layer. The steps hold only mask shapes and own anchors.
        work.append((item.glyph, masks.owner(mask), [row.edit for row in changes]))
    omitted = tuple(dict.fromkeys(skipped))
    if not work:
        raise ValueError("No editable backgrounds. " + ", ".join(omitted))
    return (
        Plan(action, text, selected, tuple(targets), omitted, tuple(geometry)),
        work,
        facts,
    )


def preview(action: str, text: str) -> Plan:
    """Show every selected target and each reason for keeping a background."""
    return _capture(action, text)[0]


def apply(plan: Plan) -> str:
    """Use the outline editor's component, rounding and anchor checks after notification."""
    current, work, facts = _capture(plan.action, plan.text)
    if current != plan:
        raise ValueError("The selection or a background changed. Preview again.")
    editor = _Editor(current)
    title = f"{plan.action} background"
    done = apply_work(work, title, facts, editor, linked_geometry=False)
    try:
        message = editor.result()
    except Exception as error:  # The edit was already notified.
        raise history.PartialWriteError(title, [error]) from error
    if plan.skipped:
        message += " Skipped " + ", ".join(plan.skipped)
    return append_note(message, done)
