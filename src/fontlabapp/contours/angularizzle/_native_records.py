# this_file: src/fontlabapp/contours/angularizzle/_native_records.py
# SPDX-License-Identifier: Apache-2.0
"""Read explicit bound native fields; never introspect arbitrary Qt properties.

Contour.segments/CurveEx sequences and transform.map follow official pyflcontour,
pycurveex and pyflshape bindings. Keep raw local nodes beside layer-space inputs.
"""

from collections.abc import Iterator
from math import isfinite
from typing import Any

from fontlabapp.contours.angularizzle.model import Path, Segment, _check_deadline
from fontlabapp.core.outline import _within_node_rounding

MATRIX = ("m11", "m12", "m13", "m21", "m22", "m23", "m31", "m32", "m33")


def number(value: Any) -> float:
    value = float(value)
    if not isfinite(value):
        raise ValueError("Angularizzle source contains nonfinite coordinates.")
    return value


def matrix(transform: Any, *, editable: bool = True) -> tuple:
    if editable and (not transform.isAffine() or not transform.isInvertible()):
        raise ValueError(
            "Angularizzle needs finite invertible affine shape transforms."
        )
    return tuple(number(getattr(transform, key)()) for key in MATRIX)


def frozen(value: Any, deadline: float) -> Any:
    """Copy native lib's explicit scalar containers, refusing opaque mutable data."""
    _check_deadline(deadline)
    if isinstance(value, dict):
        return tuple(sorted((str(k), frozen(v, deadline)) for k, v in value.items()))
    if isinstance(value, (list, tuple)):
        return tuple(frozen(v, deadline) for v in value)
    if isinstance(value, float):
        return number(value)
    if value is None or isinstance(value, (str, bool, int, bytes)):
        return value
    raise ValueError("Angularizzle cannot checkpoint an opaque layer lib value.")


def shape_record(shape: Any, deadline: float, *, include_lock: bool = True) -> tuple:
    data = shape.shapeData
    # FontLab rebuilds a component's derived contours even on a mark change.
    derived = bool(shape.isComponent)
    contours = []
    for contour in shape.contours:
        _check_deadline(deadline)
        nodes = []
        for node in contour.nodes():
            _check_deadline(deadline)
            nodes.append(
                (
                    None if derived else int(node.id),
                    number(node.position.x()),
                    number(node.position.y()),
                    int(node.nodeState),
                    str(node.name),
                )
            )
        contours.append(
            (
                None if derived else int(contour.id),
                bool(contour.closed),
                bool(contour.isTT),
                tuple(nodes),
            )
        )
    component = (str(data.componentGlyph), str(data.componentLayer)) if derived else ()
    return (
        int(shape.id),
        int(data.id),
        derived,
        bool(shape.isComposite),
        matrix(shape.transform, editable=not derived and bool(contours)),
        bool(shape.active),
        bool(shape.selected),
        number(shape.opacity),
        bool(shape.excluded),
        bool(shape.contentLocked) if include_lock else None,
        shape.pen,
        shape.brush,
        str(data.name),
        str(data.note),
        component,
        tuple(contours),
    )


def fixed_fields(record: tuple) -> tuple:
    """Retain metadata and topology when linked_metrics checks positions in glyph space."""
    shapes = []
    for shape in record[-1]:
        transform = shape[4]
        # linked_metrics checks component placement but skips derived contours.
        contours = (
            shape[-1]
            if shape[2]
            else tuple(
                (*contour[:3], tuple((n[0], n[3], n[4]) for n in contour[3]))
                for contour in shape[-1]
            )
        )
        # The link may change m31 (x translation) and advanceWidth.
        shapes.append(
            (*shape[:4], transform[:6] + transform[7:], *shape[5:-1], contours)
        )
    pins = tuple((identity, name, y) for identity, name, _, y in record[-2])
    return (*record[:4], *record[5:-2], pins, tuple(shapes))


def _dimension(points: Iterator[tuple], deadline: float) -> int:
    """Distinguish a point, a line and a contour, including self-crossings."""
    x, y = next(points)
    dx = dy = 0.0
    for u, v in points:
        _check_deadline(deadline)
        if not (dx or dy):
            dx, dy = u - x, v - y
        elif dx * (v - y) != dy * (u - x):
            return 2
    return int(bool(dx or dy))


def _rounded_paths_match(
    planned: tuple[Path, ...],
    staged: tuple[Path, ...],
    records: tuple,
    shapes: list,
    deadline: float,
) -> bool:
    """Map glyph-space differences back through each owner's linear transform."""
    if len(planned) != len(staged):
        return False
    # A shear can make collinear local nodes look non-collinear in glyph space.
    contours = (
        (i, contour[-1])
        for i, shape in enumerate(records) if not shape[2]
        for contour in shape[-1]
    )
    for want, got, (owner, nodes) in zip(planned, staged, contours, strict=True):
        _check_deadline(deadline)
        if want.closed != got.closed or len(want.segments) != len(got.segments):
            return False
        inverse = shapes[owner].transform.inverted()
        a, b, c, d = inverse.m11(), inverse.m12(), inverse.m21(), inverse.m22()
        for left, right in zip(want.segments, got.segments, strict=True):
            _check_deadline(deadline)
            if left.move != right.move or len(left.points) != len(right.points):
                return False
            for (x, y), (u, v) in zip(left.points, right.points, strict=True):
                dx, dy = u - x, v - y
                if not _within_node_rounding(a * dx + c * dy, b * dx + d * dy):
                    return False
        stored = _dimension((n[1:3] for n in nodes), deadline)
        if stored < 2 and stored < _dimension((s.points[0] for s in want.segments), deadline):
            raise ValueError("Angularizzle rounding collapsed an output contour.")
    return True


def read_layer(
    layer: Any, deadline: float, *, staged: list | None = None
) -> tuple[tuple[Path, ...], tuple, tuple]:
    """Read complete own-path order and fixed metadata; refuse unsupported writers."""
    _check_deadline(deadline)
    if layer.autoLayer:
        raise ValueError("Angularizzle cannot safely edit automatic layers.")
    if layer.tthProgram or layer.ttData.hasHints():
        raise ValueError("Angularizzle cannot safely replace TrueType hinted paths.")
    guides = []
    for guide in layer.guidelines:
        _check_deadline(deadline)
        if guide.isHint:
            raise ValueError(
                "Angularizzle cannot safely replace PostScript hinted paths."
            )
        guides.append(int(guide.id))
    paths, owners, shapes = [], [], []
    for index, shape in enumerate(layer.shapes if staged is None else staged):
        _check_deadline(deadline)
        if shape.isComposite and not shape.isComponent:
            raise ValueError("Angularizzle cannot replace nested composite contours.")
        if not shape.isComponent:
            builder = shape.shapeData.builder
            if builder is not None and not builder.isNull:
                raise ValueError(
                    "Angularizzle cannot replace a generated shape builder."
                )
            for contour in shape.contours:
                _check_deadline(deadline)
                if contour.isTT:
                    raise ValueError(
                        "Angularizzle does not support quadratic contours."
                    )
                segments = []
                for curve in contour.segments():
                    _check_deadline(deadline)
                    points = []
                    for point in curve:
                        _check_deadline(deadline)
                        mapped = shape.transform.map(point)
                        points.append((number(mapped.x()), number(mapped.y())))
                    if len(points) not in (2, 4):
                        raise ValueError(
                            "Angularizzle expects line or cubic source segments."
                        )
                    segments.append(Segment(tuple(points)))
                paths.append(Path(tuple(segments), bool(contour.closed)))
                owners.append(index)
        # Angularizzle checks locks on replacement owners, not on read-only sources.
        shapes.append(shape_record(shape, deadline, include_lock=False))
    metadata = (
        str(layer.name),
        int(layer.mark),
        str(layer.note),
        str(layer.recipe),
        number(layer.advanceWidth),
        number(layer.advanceHeight),
        str(layer.metricsLeft),
        str(layer.metricsRight),
        str(layer.metricsWidth),
        matrix(layer.transform, editable=False),
        frozen(layer.lib, deadline),
        tuple(guides),
        tuple(
            (int(a.id), str(a.name), number(a.point.x()), number(a.point.y()))
            for a in layer.anchors
        ),
        tuple(shapes),
    )
    _check_deadline(deadline)
    return tuple(paths), metadata, tuple(owners)


def clone_shape(shape: Any, deadline: float) -> Any:
    """Copy detached geometry; undo native clone's checkSmooth and old note loss."""
    _check_deadline(deadline)
    clone = shape.clone()
    if (
        clone is None
        or int(clone.id) == int(shape.id)
        or int(clone.shapeData.id) == int(shape.shapeData.id)
    ):
        raise ValueError("Angularizzle native clone did not detach its ShapeData.")
    clone.shapeData.note, clone.shapeData.name = (
        shape.shapeData.note,
        shape.shapeData.name,
    )
    clone.active, clone.selected = shape.active, shape.selected
    for field in ("opacity", "excluded", "contentLocked", "pen", "brush"):
        if getattr(shape, field) != getattr(clone, field):
            raise ValueError("Angularizzle native clone changed retained shape style.")
    if matrix(shape.transform) != matrix(clone.transform):
        raise ValueError("Angularizzle native clone changed the shape transform.")
    for old, new in zip(shape.contours, clone.contours, strict=True):
        if (bool(old.closed), bool(old.isTT)) != (bool(new.closed), bool(new.isTT)):
            raise ValueError("Angularizzle native clone changed contour topology.")
        for source, target in zip(old.nodes(), new.nodes(), strict=True):
            _check_deadline(deadline)
            if (source.position.x(), source.position.y()) != (
                target.position.x(),
                target.position.y(),
            ):
                raise ValueError("Angularizzle native clone changed node geometry.")
            target.nodeState = source.nodeState
            target.name = source.name
    _check_deadline(deadline)
    return clone
