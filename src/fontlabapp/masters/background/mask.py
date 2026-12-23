# this_file: src/fontlabapp/masters/background/mask.py
# SPDX-License-Identifier: Apache-2.0
"""Find, test and remove the mask (background) of a layer, in both native forms.

A *separate* mask is a layer of its own (``mask.Regular``) in ``glyph.layers``.
Since FontLab 9.2 a mask can also be *embedded*: shapes stored inside the layer.
``layer.getMaskLayer`` then returns a **view** of that same layer. Measured live
on 9.2.9835 (Issue 280, T06):

- Only the view's shapes are the mask's. Its ``id``, ``name``, anchors, guides,
  hints, lib and lock are the owner's: ``view.clearAnchors()`` empties the owner.
- ``view == owner`` is True in Python, so is ``view in glyph.layers``. Only
  ``isGeometryView`` tells them apart.
- ``glyph.removeLayer(view)`` and ``view.clearMask()`` do nothing;
  ``view.clone()`` copies the whole owner.
- ``owner.clearMask()`` ignores the owner's lock. Callers must check it.
- ``getMaskLayer(True)`` gives a view that stays empty until a shape is added;
  until then ``getMaskLayer(False)`` is None.
"""

from collections.abc import Iterable
from typing import Any


def is_view(layer: Any) -> bool:
    """True for a view of shapes inside another layer, False for a real layer."""
    return getattr(layer, "isGeometryView", False) is True


def owner(layer: Any) -> Any:
    """Return the real layer behind ``layer`` (itself when it is no view)."""
    return layer.ownerLayer if is_view(layer) else layer


def embeds(layer: Any) -> bool:
    """True when this FontLab stores new masks inside the layer (9.2 or later)."""
    return hasattr(layer, "hasEmbeddedMask")


def find(layer: Any) -> Any | None:
    """Return the mask FontLab shows for a foreground layer, or None. Create nothing.

    A mask has no mask: asking one natively returns its foreground instead.
    """
    if getattr(layer, "isMaskLayer", False):
        return None
    mask = layer.getMaskLayer(False)
    if (
        mask is None
        or getattr(mask, "isNull", False)
        or not getattr(mask, "isValid", True)
    ):
        return None
    return mask


def embedded(layer: Any) -> Any | None:
    """Return the view of a non-empty embedded mask, or None."""
    mask = find(layer)
    return mask if is_view(mask) else None


def separate(layer: Any) -> Any | None:
    """Return the separate mask layer, also when an embedded mask hides it."""
    mask = find(layer)
    if not is_view(mask):
        return mask
    if not getattr(layer, "hasLegacyMask", False):
        return None
    for other in layer.glyph.layers:
        if other.isMaskLayer:
            body = other.getMaskLayer(False)
            if body is not None and int(body.id) == int(layer.id):
                return other
    return None


def shared_reason(owners: Iterable[tuple[str, bool, bool]]) -> str:
    """Name the protected owner of a separate mask, from live or captured facts."""
    for name, locked, automatic in owners:
        if locked or automatic:
            reason = "locked" if locked else "automatic"
            return f"shares its background with {reason} layer {name}"
    return ""


def write_refusal(layer: Any, mask: Any | None) -> str:
    """Check a foreground and its mask, including owners outside the selection."""
    if layer.isLocked or (mask is not None and mask.isLocked):
        return "locked"
    if layer.autoLayer or (mask is not None and mask.autoLayer):
        return "automatic"
    if mask is None or is_view(mask):
        return ""
    return shared_reason(
        (other.name, other.isLocked, other.autoLayer)
        for other in layer.glyph.layers
        if not other.isMaskLayer
        and int(other.id) != int(layer.id)
        and (candidate := separate(other)) is not None
        and int(candidate.id) == int(mask.id)
    )


def embedded_shapes(layer: Any) -> list[Any]:
    """Return the shapes of the embedded mask; they go wherever the layer goes."""
    view = embedded(layer)
    return [] if view is None else list(view.shapes)


def own_anchors(mask: Any) -> tuple[Any, ...]:
    """Return the mask's own anchors: none for a view, which shows its owner's."""
    return () if mask is None or is_view(mask) else tuple(mask.anchors)


def own_guides(mask: Any) -> tuple[Any, ...]:
    """Return the mask's own guides: none for a view, which shows its owner's."""
    return () if mask is None or is_view(mask) else tuple(mask.guidelines)


def remove(glyph: Any, mask: Any) -> None:
    """Remove exactly this mask, never the layer that owns it. Check locks before."""
    if is_view(mask):
        layer = mask.ownerLayer
        # On an empty view clearMask() would remove the separate mask instead.
        if not layer.hasEmbeddedMask:
            return
        layer.clearMask()
        if layer.hasEmbeddedMask:
            raise RuntimeError("FontLab did not clear the background.")
        return
    if not mask.isMaskLayer:
        raise ValueError(f"'{mask.name}' is not a background; it was kept.")
    glyph.removeLayer(mask)
    if any(int(layer.id) == int(mask.id) for layer in glyph.layers):
        raise RuntimeError("FontLab did not remove the background.")
