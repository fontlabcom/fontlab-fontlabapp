# this_file: src/fontlabapp/contours/near_miss/native.py
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Read selected layers and explicit associated-master JSON.

Package stem getters use the active key master; FontMetrics silently falls back
for unknown names. Avoid both. The established get_font_info read serializes
named fontMaster records, fontStemsH/V and zero-omitted metrics. Never call a
master/selection/font writer. Native serialization/getter preservation is pending.
"""

import re
from time import monotonic
from typing import Any

import fontlabapp.masters.layers.selection as selection
import fontlabapp.contours.near_miss.model as report
import fontlabapp.core.scripting as scripting  # noqa: PLR0402 - the package __getattr__ is native
from fontlabapp import _native


def _parents(deadline: float) -> tuple:
    """Use the displayed layer in modern editors and layer zero otherwise."""
    selection._check(deadline)
    document = selection._document(deadline)
    package, slots = document.package, []
    if document.context[2] == "font":
        names = selection.names_font_window_selection(
            expected_fg_id=scripting.font_id(package), deadline=deadline
        )
        for name in names:
            selection._check(deadline)
            slots.append((package.findName(name), None))
    else:
        for block in document.blocks:
            selection._check(deadline)
            for index in range(int(block.glyphsCount())):
                selection._check(deadline)
                info = block.getGlyphAt(index)
                if info is not None and (info.isSelected or info.isActive):
                    slots.append((info.glyph, info))
    layers, identities, skipped = [], [], []
    for glyph, info in slots:
        selection._check(deadline)
        if glyph is None or glyph.isNull or int(glyph.package.id) != int(package.id):
            raise ValueError("A selected glyph is missing or belongs to another font.")
        if hasattr(info, "activeLayer"):
            layer = scripting.presented_layer(info)
            if layer is None or layer.isNull:
                skipped.append(str(glyph.name))
                continue
        else:
            owned = glyph.layers
            layer = owned[0] if owned else None
        if (
            layer is None
            or layer.isNull
            or not layer.isValid
            or int(layer.glyph.id) != int(glyph.id)
        ):
            raise ValueError("A selected glyph has no valid owned layer.")
        layers.append(layer)
        identities.append(
            (int(glyph.id), int(glyph.fgGlyphId), str(glyph.name), int(layer.id))
        )
    return (
        document.context,
        package,
        tuple(layers),
        tuple(identities),
        document.carriers,
        tuple(skipped),
    )


def _master(data: dict, layer: str) -> tuple:
    """Resolve native name association explicitly; never fall back to key master."""
    name = re.split(r"[:#@]", layer, maxsplit=1)[0]
    masters = data.get("masters")
    if not isinstance(masters, (list, tuple)):
        raise TypeError("Unreadable native master domain.")
    matches = [
        entry.get("fontMaster")
        for entry in masters
        if isinstance(entry, dict)
        and isinstance(entry.get("fontMaster"), dict)
        and entry["fontMaster"].get("name") == name
    ]
    if len(matches) != 1:
        raise ValueError("The selected layer has no unique associated named master.")
    master = matches[0]
    metrics = tuple(
        report.number(master.get(key, 0))
        for key in ("ascender", "capsHeight", "xHeight", "descender")
    )
    stems = []
    for key in ("fontStemsH", "fontStemsV"):
        values = master.get(key, [])
        if not isinstance(values, (list, tuple)) or any(
            not isinstance(v, dict) for v in values
        ):
            raise ValueError("Unreadable associated-master stem list.")
        stems.append(tuple(report.number(v.get("value", 0)) for v in values))
    return name, metrics, *stems


def _paths(layer: Any, deadline: float) -> tuple:
    """Map own nodes to layer coordinates and preserve Glyphs closed-node order."""
    paths, states = [], []
    for shape in layer.shapes:
        selection._check(deadline)
        if type(shape.isComponent) is not bool:
            raise ValueError("Unreadable shape role.")
        if shape.isComponent:
            states.append((int(shape.id), "component"))
            continue
        if shape.isComposite:
            raise ValueError(
                "Generated shape geometry is unsupported; no partial report."
            )
        transform = shape.transform
        matrix = tuple(
            report.number(getattr(transform, f"m{i}{j}")())
            for i in (1, 2, 3)
            for j in (1, 2, 3)
        )
        if (matrix[2], matrix[5], matrix[8]) != (0, 0, 1):
            raise ValueError("Projective shape transform is unsupported.")
        states.append((int(shape.id), matrix))
        for contour in shape.contours:
            selection._check(deadline)
            if type(contour.closed) is not bool or type(contour.isTT) is not bool:
                raise ValueError("Unreadable native contour topology.")
            nodes, identities = [], []
            for node in contour.nodes():
                selection._check(deadline)
                if node.isNull:
                    raise ValueError("A contour contains a null node.")
                flags = (node.isOn(), node.isOff(), node.isCurve())
                if any(type(v) is not bool for v in flags) or sum(flags) != 1:
                    raise ValueError("Unreadable native node role.")
                point = transform.map(node.position)
                nodes.append(
                    report.Node(
                        (report.number(point.x()), report.number(point.y())),
                        not flags[0],
                    )
                )
                identities.append((int(node.id), flags))
            if contour.isTT and any(node.off for node in nodes):
                raise ValueError(
                    "Quadratic TrueType controls are unsupported; no partial report."
                )
            if contour.closed and nodes:
                nodes = nodes[1:] + nodes[:1]
            paths.append(tuple(nodes))
            states.append(
                (int(contour.id), contour.closed, contour.isTT, tuple(identities))
            )
    return tuple(paths), tuple(states)


def _read(selected: tuple, deadline: float) -> tuple:
    """Read each captured layer against its own associated master."""
    _context, package, layers, identities, _, _ = selected
    data = _native("fontpr").call("get_font_info", font_id=scripting.font_id(package))
    if not isinstance(data, dict):
        raise TypeError("Unreadable native font info.")
    rows, states = [], []
    for layer, identity in zip(layers, identities):
        selection._check(deadline)
        master, metrics, horizontal, vertical = _master(data, str(layer.name))
        paths, path_ids = _paths(layer, deadline)
        rows.append(
            report.Glyph(
                identity[2],
                str(layer.name),
                master,
                metrics,
                horizontal,
                vertical,
                paths,
            )
        )
        states.append((identity, path_ids))
    selection._check(deadline)
    result = tuple(rows)
    report.findings(result, deadline)
    return result, tuple(states)


def capture() -> tuple[report.Glyph, ...]:
    """Fence all selection, layer geometry and master values twice.

    Python checkpoints bound two seconds; native calls are not preemptible.
    Name any intermediate slots without a layer. Never substitute the active master.
    """
    deadline = monotonic() + 2.0
    first = _parents(deadline)
    if not first[2]:
        selection._report_skipped(first[5], False)
        raise ValueError("Select glyphs before running Close But No Cigar.")
    rows = _read(first, deadline)
    second = _parents(deadline)
    repeated = _read(second, deadline)
    final = _parents(deadline)
    context = selection.document_context(deadline)
    selection._check(deadline)
    if (
        (first[0], first[3]) != (second[0], second[3])
        or (second[0], second[3]) != (final[0], final[3])
        or first[5] != second[5]
        or second[5] != final[5]
        or rows != repeated
        or final[0] != context
    ):
        raise ValueError(
            "Font, selection, layers, masters or geometry changed; refresh."
        )
    selection._report_skipped(final[5], True)
    return rows[0]
