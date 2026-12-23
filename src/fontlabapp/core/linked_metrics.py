# this_file: src/fontlabapp/core/linked_metrics.py
# SPDX-License-Identifier: Apache-2.0
"""Compare linked layers in glyph coordinates across FontLab's metrics update."""

import math
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, NamedTuple

LINK_FIELDS = ("metricsLeft", "metricsRight", "metricsWidth")
_IDENTITY = (1, 0, 0, 1, 0, 0)
_MATRIX_TOLERANCE = 1e-6
#: ``flNode`` state bits of the editor: Selected, Preview and ReadyToEdit.
_VIEW_STATE = 0xE0


def formulas(layer: Any, *, keep_slots: bool = False) -> tuple[str, ...]:
    """Keep left, right and width distinct for verification, omit empty slots for display."""
    values = tuple(str(getattr(layer, field, "") or "").strip() for field in LINK_FIELDS)
    if keep_slots and any(values):
        return values
    return tuple(filter(None, values))


class _Geometry(NamedTuple):
    fields: tuple[str, ...]
    structure: tuple
    points: tuple
    components: tuple
    advance: float

    @property
    def formulas(self) -> tuple[str, ...]:
        return tuple(filter(None, self.fields))


def _matrix(item: Any) -> tuple:
    transform = getattr(item, "transform", None)
    if transform is None:
        return getattr(item, "matrix", _IDENTITY)
    return (
        transform.m11(),
        transform.m12(),
        transform.m21(),
        transform.m22(),
        transform.dx() if hasattr(transform, "dx") else transform.m31(),
        transform.dy() if hasattr(transform, "dy") else transform.m32(),
    )


def _map(matrix: tuple, x: float, y: float) -> tuple[float, float]:
    a, b, c, d, e, f = matrix
    return a * x + c * y + e, b * x + d * y + f


def capture(layer: Any, *, shapes: Iterable[Any] | None = None) -> _Geometry | None:
    """Freeze linked geometry after writing and before update(). Unlinked layers cost no outline read."""
    return planned(layer, (), shapes=shapes)


def planned(
    layer: Any,
    moves: Iterable,
    placed: Iterable = (),
    *,
    shapes: Iterable[Any] | None = None,
    anchors: Iterable[Any] | None = None,
    unlinked: bool = False,
) -> _Geometry | None:
    """Use planned local node positions and component placements when available.

    ``unlinked`` also freezes a layer without links.

    ``structure`` leaves out the contour and node IDs and the node selection of an
    element with includes. FontLab copies the contours of such a group again from
    its elements, with new IDs and the selection of those elements
    (``flgroupshapesbuilder.cpp``). ``points`` keeps the node order.
    """
    fields = getattr(layer, "formulas", None)
    if fields is None:
        fields = formulas(layer, keep_slots=True)
    if not fields:
        if not unlinked:
            return None
        fields = ("",) * len(LINK_FIELDS)
    from fontlabapp.core.scripting import _native_id

    positions = {_native_id(n): (x, y, smooth) for n, x, y, smooth in moves}
    matrices = {_native_id(shape): matrix for shape, matrix in placed}
    structure, points, components = [], [], []
    for shape in getattr(layer, "shapes", ()) if shapes is None else shapes:
        component = getattr(shape, "isComponent", getattr(shape, "component", False))
        structure.append(("shape", bool(component), getattr(shape, "id", None)))
        matrix = _matrix(shape)
        if component:
            data = getattr(shape, "shapeData", None)
            structure.append(
                (
                    getattr(data, "componentGlyph", None),
                    getattr(data, "componentLayer", None),
                )
            )
            components.append(matrices.pop(_native_id(shape), matrix))
            continue
        # Transform Studio snapshots mark a group as ``linked``.
        copied = bool(
            list(getattr(shape, "includesList", ()) or ()) or getattr(shape, "linked", False)
        )
        for contour in shape.contours:
            structure.append(
                (
                    "contour",
                    None if copied else getattr(contour, "id", None),
                    getattr(contour, "closed", None),
                    getattr(contour, "isTT", getattr(contour, "tt", None)),
                )
            )
            local = _matrix(contour)
            nodes = contour.nodes
            for node in nodes() if callable(nodes) else nodes:
                move = positions.pop(_native_id(node), None) if positions else None
                if move is not None:
                    x, y, smooth = move
                elif hasattr(node, "x"):
                    x, y, smooth = node.x, node.y, None
                else:
                    x, y, smooth = node.position.x(), node.position.y(), None
                on = node.isOn() if hasattr(node, "isOn") else getattr(node, "on", None)
                state = getattr(node, "nodeState", None)
                if copied and state is not None:
                    state = int(state) & ~_VIEW_STATE
                structure.append(
                    (
                        "node",
                        None if copied else getattr(node, "id", None),
                        state,
                        None if copied else getattr(node, "selected", None),
                        on,
                        getattr(node, "smooth", None) if smooth is None else smooth,
                    )
                )
                points.append(_map(matrix, *_map(local, x, y)))
    if positions or matrices:
        raise ValueError("The selection no longer belongs to this layer.")
    for pin in getattr(layer, "anchors", ()) if anchors is None else anchors:
        if isinstance(pin, tuple):
            name, x, y = pin
        else:
            name, x, y = str(pin.name), pin.point.x(), pin.point.y()
        structure.append(("anchor", name))
        points.append((x, y))
    advance = getattr(layer, "advanceWidth", getattr(layer, "advance", 0))
    return _Geometry(fields, tuple(structure), tuple(points), tuple(components), float(advance))


def _pins(layer: Any) -> Iterable[tuple[int, str, float, float]]:
    from fontlabapp.core.scripting import _native_id

    for index, pin in enumerate(getattr(layer, "anchors", ())):
        if isinstance(pin, tuple):
            # Transform Studio snapshots keep the same pin order throughout.
            yield index, *pin
        else:
            yield _native_id(pin), str(pin.name), pin.point.x(), pin.point.y()


def _nonzero_anchors(layer: Any) -> set[int]:
    """Only surviving originals can make a new move to the origin (fl#8527)."""
    return {key for key, _, x, y in _pins(layer) if x or y}


def _component_placed(want: Sequence[float], got: Sequence[float]) -> bool:
    """Whether a component kept its planned matrix. FontLab rounds the offset to whole units."""
    near = (1e-6,) * 4 + (0.5 + 1e-6,) * 2
    return all(abs(a - b) <= limit for a, b, limit in zip(want, got, near, strict=True))


def _rounded(planned: float, stored: float) -> bool:
    """Whether FontLab can have rounded a fractional coordinate."""
    return float(stored).is_integer() and not float(planned).is_integer()


def _shifts(x: float, u: float, margin: float) -> tuple[float, float]:
    """The x shifts that can explain ``x`` stored as the whole number ``u``.

    FontLab rounds a fractional coordinate when it is stored and again after the
    link moved the layer, so it can be off by both roundings.
    """
    return (
        min(u - x, u - math.floor(x + 0.5)) - margin,
        max(u - x, u - math.ceil(x - 0.5)) + margin,
    )


def shift(
    expected: Any,
    actual: Any,
    tolerance: float = 0.5,
    *,
    radial: bool = False,
    moved_anchors: Iterable[str] = (),
    original_anchors: set[int] | None = None,
    bases: Sequence[tuple[Any, _Geometry | None, tuple]] = (),
) -> float:
    """Return the common x displacement. A link never excuses a second displacement or a y change.

    ``bases`` (see ``linked_bases``) allows for the components that FontLab
    moved because a link moved their base.
    """
    # Check raw positions before normalising x, including unselected pins.
    moved = set(moved_anchors)
    if moved:
        # Copy From Glyph moves the last pin with each name.
        last = {name: key for key, name, _, _ in _pins(actual) if name in moved}
        original_anchors = set(last.values()).union(original_anchors or ())
    if original_anchors:
        for key, name, x, y in _pins(actual):
            if key in original_anchors and (x, y) == (0, 0):
                raise ValueError(
                    f"{name} moved to 0, 0. Redo cannot restore it. Use Edit > Undo"
                )
    if expected is None:
        return 0.0
    before = expected if isinstance(expected, _Geometry) else capture(expected)
    if before is None:
        return 0.0
    after = planned(actual, (), unlinked=bool(bases))
    if (
        after is None
        or before.fields != after.fields
        or before.structure != after.structure
    ):
        raise ValueError("The linked layer structure or metrics links changed.")
    if not math.isfinite(after.advance):
        raise ValueError("The linked advance is not finite.")
    dx = None
    low, high = -math.inf, math.inf
    matrix_tolerance = min(tolerance, _MATRIX_TOLERANCE)
    moves = [
        shift(old, base, bases=inner) if base is not None else 0.0 for base, old, inner in bases
    ] or [0.0] * len(after.components)
    for want, got, base_moved in zip(before.components, after.components, moves, strict=True):
        if not all(abs(b - a) <= matrix_tolerance for a, b in zip(want[:4], got[:4], strict=True)):
            raise ValueError("Component placement differs from the plan.")
        # FontLab rounds a fractional component offset to whole units.
        if not abs(got[5] - want[5]) <= (
            0.5 + matrix_tolerance if _rounded(want[5], got[5]) else matrix_tolerance
        ):
            raise ValueError("Component placement differs from the plan.")
        if base_moved:
            # FontLab moved the component against its base and rounded both.
            near = 1.5 if _rounded(want[4], got[4]) else 1.0
            x = got[4] + base_moved - want[4]
            low, high = max(low, x - near), min(high, x + near)
            continue
        if _rounded(want[4], got[4]):
            left, right = _shifts(want[4], got[4], 0.5)
            low, high = max(low, left), min(high, right)
            continue
        if dx is None:
            dx = got[4] - want[4]
        if not abs(got[4] - want[4] - dx) <= matrix_tolerance:
            raise ValueError("Component placement differs from the plan.")
    if not before.points and not before.components:
        return 0.0
    # Intersect the x shifts allowed by each rounded point. An unrounded component
    # fixes the translation more precisely than the outline coordinates.
    if dx is not None:
        low, high = max(low, dx), min(high, dx)
    if low > high:
        raise ValueError("Component placement differs from the plan.")
    whole: set[float] = set()  # movements of points planned on whole units
    exact = True  # all of them moved by whole units
    least, most = -math.inf, math.inf  # the shifts that the points alone allow
    for (x, y), (u, v) in zip(before.points, after.points, strict=True):
        delta, dy = float(u - x), v - y
        if not math.isfinite(delta) or not abs(dy) <= tolerance:
            raise ValueError("A node or anchor differs from the plan.")
        margin = math.sqrt(tolerance**2 - dy**2) if radial else tolerance
        left, right = delta - margin, delta + margin
        if tolerance >= 0.5 and _rounded(x, u):
            left, right = _shifts(x, u, margin)
        low, high = max(low, left), min(high, right)
        least, most = max(least, left), min(most, right)
        if float(x).is_integer():
            exact = exact and delta.is_integer()
            if delta.is_integer():
                whole.add(delta)
    # Do not split a one-unit error between two already integral movements.
    if low > high or (dx is None and tolerance < 1 and len(whole) > 1):
        raise ValueError("A node or anchor differs from the plan.")
    whole_shift = None
    if exact and len(whole) == 1 and least <= (moved_by := next(iter(whole))) <= most:
        # The whole nodes show the shift itself, so a component offset may only be
        # rounded. Fractional nodes that contradict it mean a fractional shift.
        for want, got, base_moved in zip(before.components, after.components, moves, strict=True):
            if base_moved or not _rounded(want[4], got[4]):
                continue
            if abs(got[4] - want[4] - moved_by) > 0.5 + matrix_tolerance:
                raise ValueError("Component placement differs from the plan.")
        if low <= moved_by <= high:
            whole_shift = moved_by
    # A sole object cannot corroborate its own displacement. For a width-only
    # link, require both a common shift and a matching change in advance.
    sole = len(before.points) + len(before.components) == 1
    if sole or not any(before.fields[:2]):
        if low <= 0 <= high:
            return 0.0
        advance_delta = after.advance - before.advance
        if (
            (not sole or before.fields[0])
            and low - matrix_tolerance <= advance_delta <= high + matrix_tolerance
        ):
            return advance_delta
        raise ValueError("No independent evidence of a linked horizontal shift.")
    return low + (high - low) / 2 if whole_shift is None else whole_shift


def linked_bases(layer: Any, cache: dict[tuple[str, str], tuple]) -> tuple[tuple, ...]:
    """``(base layer, its geometry, its own linked bases)`` per component.

    A base without links, or one that leads back to itself, is ``(None, None, ())``.
    ``cache``: one empty dict for all layers of one write in one font. It holds
    each base layer once, by glyph and master name.

    FontLab moves a component the opposite way when a link moves its base, so
    the drawing stays in place. Call this after all writes and before the
    history notification. Return ``()`` when no base is linked.
    """
    package = getattr(getattr(layer, "glyph", None), "package", None)
    if package is None:
        return ()
    bases = []
    for shape in layer.shapes:
        if not shape.isComponent:
            continue
        name = str(getattr(getattr(shape, "shapeData", None), "componentGlyph", ""))
        key = name, str(layer.name)
        if key not in cache:
            cache[key] = None, None, ()  # a component loop ends here
            glyph = package.findName(name)
            rows = () if glyph is None or getattr(glyph, "isNull", False) else glyph.layers
            base = next((row for row in rows if str(row.name) == key[1]), None)
            before = None if base is None else capture(base)
            if before is not None:
                cache[key] = base, before, linked_bases(base, cache)
        bases.append(cache[key])
    return tuple(bases) if any(row[0] is not None for row in bases) else ()


def follows(expected: Any, actual: Any, bases: Sequence[tuple]) -> bool:
    """Whether a layer without links differs from the plan only because its bases moved."""
    before = expected if isinstance(expected, _Geometry) else planned(expected, (), unlinked=True)
    try:
        return not shift(before, actual, bases=bases) and before.advance == planned(actual, (), unlinked=True).advance
    except ValueError:
        return False


def for_work(work: Iterable) -> dict[str, tuple[str, ...]]:
    """Include every linked target in the result, even if only its advance changed."""
    return {glyph.name: f for glyph, layer, _ in work if (f := formulas(layer))}


def preview(names: Iterable[str]) -> str:
    glyphs = ", ".join(dict.fromkeys(names))
    return f"Linked sidebearings stay as they are: {glyphs}." if glyphs else ""


def result(linked: Mapping[str, tuple[str, ...]]) -> str:
    if not linked:
        return ""
    if len(linked) == 1:
        name, expressions = next(iter(linked.items()))
        return f"{name} keeps its linked sidebearings ({', '.join(filter(None, expressions))})."
    return f"{len(linked)} glyphs keep their linked sidebearings."


def tooltip(widget: Any, names: Iterable[str]) -> None:
    if hasattr(widget, "setToolTip"):
        widget.setToolTip(", ".join(dict.fromkeys(names)))
