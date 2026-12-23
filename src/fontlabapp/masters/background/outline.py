# this_file: src/fontlabapp/masters/background/outline.py
# SPDX-License-Identifier: Apache-2.0
"""Copy Outline To Mask and the common one-step writer for Background Tools."""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from time import monotonic
from typing import Any

import fontlabapp.core.history.glyphs as history
import fontlabapp.masters.background.mask as masks
from fontlabapp.contours.copy import contour_shapes, restore_shape

TITLE = "Copy Outline To Mask"
MODES = ("Replace mask", "Add to mask")


@dataclass(frozen=True)
class Row:
    """Preview counts and a refusal, or a writable glyph and foreground layer."""

    glyph: Any = field(compare=False)
    master: str
    layer: Any = field(compare=False)
    outline: int
    mask_now: int
    mask_after: int
    mask_components: int = 0
    note: str = ""
    signature: tuple = field(default=(), kw_only=True)


def mask_cell(row: Row) -> str:
    """Show the component count too, since Replace removes components."""
    if not row.mask_components:
        return str(row.mask_now)
    word = "component" if row.mask_components == 1 else "components"
    return f"{row.mask_now} + {row.mask_components} {word}"


def refusal(layer: Any, mask: Any | None) -> str:
    """A mask asked for its own mask returns the foreground. Never write there."""
    if layer.isMaskLayer or masks.is_view(layer):
        return "select a foreground layer"
    if mask is not None:
        if not mask.isMaskLayer or mask.glyph.id != layer.glyph.id:
            return "invalid background"
        if masks.is_view(mask) and masks.owner(mask).id != layer.id:
            return "background belongs to another layer"
    return masks.write_refusal(layer, mask)


def _counts(mask: Any | None) -> tuple[int, int]:
    if mask is None:
        return 0, 0
    shapes = list(mask.shapes)
    return (
        sum(len(s.contours) for s in shapes if not s.isComponent),
        sum(1 for s in shapes if s.isComponent),
    )


def survey(
    package: Any,
    names: Sequence[str],
    all_masters: bool,
    replace: bool,
    facts: history.AutoFacts,
    *,
    selection_count: int | None = None,
    deadline: float | None = None,
) -> list[Row]:
    """Use each foreground's outline or the same selection for every target."""
    if not names:
        raise ValueError("Select glyphs in the Font window, then press Refresh.")
    masters = list(package.masters) if all_masters else [package.master]
    rows = []
    for name in dict.fromkeys(names):
        glyph = package.findName(name)
        if glyph is None or glyph.isNull:
            continue
        reason = history.refusal(facts, name, "geometry")
        used = set()
        for master in masters:
            if deadline is not None and monotonic() >= deadline:
                raise TimeoutError("Reading the font took too long. Try again.")
            layer = glyph.findLayer(master)
            if layer is None or layer.isNull or not layer.isValid:
                rows.append(
                    Row(glyph, master, None, 0, 0, 0, note="no layer in this master")
                )
                continue
            mask = masks.find(layer)
            note = (
                "automatic layer" if layer.autoLayer else reason or refusal(layer, mask)
            )
            if not note and mask is not None and mask.id in used:
                note = "background already targeted in another master"
            count = 0 if note else selection_count
            if count is None:
                count = sum(len(s.contours) for s in contour_shapes(layer))
            if not count:
                rows.append(
                    Row(glyph, master, layer, 0, 0, 0, note=note or "no outline")
                )
                continue
            if mask is not None:
                used.add(mask.id)
            now, components = _counts(mask)
            state = (
                package.id,
                name,
                glyph.id,
                glyph.currentHistoryState(),
                layer.id,
                mask.id if mask is not None else None,
                replace,
            )
            rows.append(
                Row(
                    glyph,
                    master,
                    layer,
                    count,
                    now,
                    count if replace else count + now,
                    components,
                    signature=state,
                )
            )
    return rows


def plan(
    package: Any, names: Sequence[str], all_masters: bool, replace: bool
) -> list[Row]:
    """Preview each master of the selected glyphs without creating masks."""
    return survey(
        package, names, all_masters, replace, history.scan_auto_facts(package)
    )


def write_masks(
    title: str,
    rows: Sequence[Row],
    replace: bool,
    facts: history.AutoFacts,
    shapes_for: Callable[[Row], Iterable[Any]],
    *,
    deadline: float | None = None,
) -> history.Committed:
    """Write detached shapes only. Notify real layers and retain removed builders."""
    if not rows:
        return history.Committed((), ())
    targets, layers, retain = [], [], []
    for row in rows:
        mask = masks.find(row.layer)
        if reason := row.note or refusal(row.layer, mask):
            raise ValueError(f"{row.glyph.name} ({row.master}) — {reason}")
        removed = set()
        targets.append((row, mask, removed))
        if mask is not None:
            layers.append(masks.owner(mask))
            if replace:
                for shape in mask.shapes:
                    removed.add(shape.id)
                    retain.extend(history.component_history(shape))
        elif masks.embeds(row.layer):
            layers.append(row.layer)
    glyphs = list({row.glyph.id: row.glyph for row in rows}.values())

    written = []

    def mutate() -> list[Any]:
        made = []
        for row, mask, _removed in targets:
            if deadline is not None and monotonic() >= deadline:
                raise RuntimeError(
                    f"Stopped at '{row.glyph.name}': time limit reached."
                )
            shapes = list(shapes_for(row))
            if not shapes or sum(len(s.contours) for s in shapes) != row.outline:
                raise RuntimeError(f"The outline of '{row.glyph.name}' changed.")
            if mask is None:
                mask = row.layer.getMaskLayer(True)
                if (
                    mask is None
                    or mask.isNull
                    or not mask.isValid
                    or refusal(row.layer, mask)
                ):
                    raise RuntimeError(
                        f"Could not create a safe background for '{row.glyph.name}'."
                    )
                if not masks.is_view(mask):
                    made.append(mask)
            elif replace:
                for old in list(mask.shapes):
                    mask.removeShape(old)
            written.append((mask.id, masks.is_view(mask)))
            for shape in shapes:
                mask.addShape(shape)
            mask.changed()
            if mask.update() is False:
                raise RuntimeError(
                    f"Could not update the background of '{row.glyph.name}'."
                )
        return made

    def read_back() -> Iterable[str]:
        for (row, _, removed), identity in zip(targets, written, strict=True):
            mask = masks.find(row.layer)
            count, parts = _counts(mask)
            expected = 0 if replace else row.mask_components
            label = f"{row.glyph.name} ({row.master})"
            if count != row.mask_after:
                yield f"{label}: background has {count} contours, planned {row.mask_after}"
            elif mask is None or (mask.id, masks.is_view(mask)) != identity:
                yield f"{label}: background changed during copy"
            elif any(s.id in removed for s in mask.shapes):
                yield f"{label}: background still has old shapes"
            if parts != expected:
                yield f"{label}: background has {parts} components, planned {expected}"

    return history.commit(
        title,
        layers,
        glyphs,
        mutate,
        operation="geometry",
        facts=facts,
        read_back=read_back,
        retain=retain,
    )


def detached_clone(shape: Any) -> Any:
    """Refuse a clone that would repair or remove contours on the source."""
    clone = shape.clone()
    if (
        clone is None
        or clone.id == shape.id
        or clone.shapeData.id == shape.shapeData.id
    ):
        raise ValueError("FontLab could not make an independent copy of the outline.")
    return clone


def _copies(row: Row) -> Iterable[Any]:
    for shape in contour_shapes(row.layer):
        clone = detached_clone(shape)
        restore_shape(shape, clone)
        yield clone


def apply(
    package: Any,
    names: Sequence[str],
    all_masters: bool,
    replace: bool,
    rows: Sequence[Row],
) -> dict[str, Any]:
    """Recheck the preview, copy non-component shapes and disclose queued updates."""
    facts = history.scan_auto_facts(package)
    current = survey(package, names, all_masters, replace, facts)
    if current != list(rows):
        raise ValueError(
            "The selection or font changed. Press Refresh to preview again."
        )
    todo = [row for row in current if not row.note]
    created = sum(masks.find(row.layer) is None for row in todo)
    done = write_masks(TITLE, todo, replace, facts, _copies)
    return {
        "pending_note": done.pending_note,
        "pending_updates": done.pending_updates,
        "layers": len(todo),
        "glyphs": len({row.glyph.id for row in todo}),
        "contours": sum(row.outline for row in todo),
        "created": created,
        "mismatches": list(done.mismatches),
    }
