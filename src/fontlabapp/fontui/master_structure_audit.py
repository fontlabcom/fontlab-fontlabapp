# this_file: src/fontlabapp/fontui/master_structure_audit.py
# SPDX-License-Identifier: Apache-2.0
"""S61 Master Structure Audit: master and layer compatibility reports.

Routes reuse the capture/render pair of Master Node Compatibility Report and
Why You Not Compatible?. Structural source checks only; read-only; not an
export-compatibility certificate.
"""

from typing import Any

from .snapshot_audit import show_snapshots

ABOUT = (
    "Master Structure Audit: structural compatibility reports, read-only.\n"
    "Source: https://github.com/fontlabcom/fontlab-fontlabapp\n"
    "Menus: https://github.com/fontlabcom/fontlab-python-scriptmix\n"
    "Credits: Fernando D\u00edaz and Reset Type Studio (Apache-2.0, 2025) Master Node Compatibility Report; Simon Cozens (MIT) Why You Not Compatible; FontLab App contributors (Apache-2.0)."
)


def routes() -> tuple:
    """Build the route table lazily so importing stays free of native modules."""
    from fontlabapp.masters.layers.compatibility import (
        model as layers_model,
        native as layers_native,
    )
    from fontlabapp.masters.node_report import (
        model as node_model,
        native as node_native,
    )

    return (
        (
            "Master Node Compatibility Report",
            "Selected glyphs, every master against the first: paths, nodes, lines, curves, handles and first differing node.",
            node_native.capture,
            node_model.render,
            lambda rows: f"{len(rows)} unique selected glyphs. No font changes.",
        ),
        (
            "Why You Not Compatible",
            "Adjacent foreground layers: path and node counts and types, anchor and component name sets.",
            layers_native.capture,
            layers_model.render,
            lambda rows: (
                f"Snapshot: {len(rows)} selected occurrences. Refresh after changes."
            ),
        ),
    )


def show(*, only: str | None = None, parent: Any = None) -> Any:
    """Open Master Structure Audit, or only the named report's tab."""
    return show_snapshots(
        "Master Structure Audit", routes(), ABOUT, parent=parent, only=only
    )


def selected_slots(deadline: float) -> Any:
    """Keep editor occurrences intact. The Font window has no per-slot layers."""
    import fontlab
    from fontlabapp.masters.layers.selection import capture

    if fontlab.flWorkspace.instance().activeFontPanel is None:
        return capture(deadline)
    return None


def named_slots(package: Any, names: list[str]) -> Any:
    """Bind the Doctor's typed glyph names to the same readers as editor slots."""
    from fontlabapp.masters.layers.selection import LayerOccurrence, LayerSelection

    rows = []
    for index, name in enumerate(names):
        glyph = package.findName(name)
        if glyph is None or glyph.isNull or glyph.name != name:
            raise ValueError(f"Missing glyph {name}.")
        layer = glyph.findLayer(package.master)
        if layer is None or layer.isNull:
            raise ValueError(f"{name} is missing a valid master layer.")
        rows.append(LayerOccurrence(package, glyph, layer, 0, index))
    return LayerSelection((package.id, package.master), tuple(rows))


def report_for(kind: str, slots: Any, deadline: float) -> str:
    """Fence the same native topology as the standalone reports, including hidden nodes."""
    from fontlabapp.contours.point_counts import model as points, native as point_reader
    from fontlabapp.masters.layers.compatibility import (
        model as why,
        native as layer_reader,
    )
    from fontlabapp.masters.node_report import model as nodes, native as node_reader
    from fontlabapp.masters.point_counts import (
        model as masters,
        native as master_reader,
    )

    if kind == "node":
        reader, render = node_reader, nodes.render
    elif kind == "why":
        reader, render = layer_reader, why.render
    elif kind == "points":
        reader, render = point_reader, points.render
    elif kind == "master points":
        reader, render = master_reader, masters.render
    else:
        raise ValueError(f"Unknown report: {kind}")
    first = slots()
    if not first.occurrences and kind != "master points":
        raise ValueError("Choose glyphs first.")
    rows = reader._read(first, deadline)
    again = slots()
    if first != again or rows != reader._read(again, deadline) or first != slots():
        raise ValueError("Selection or layer structure changed. Refresh the report.")
    if kind == "node":
        return render(tuple({row[0]: row[-1] for row in rows}.values()))
    if kind == "master points":
        return render(
            tuple(state[2] for _, states in rows for state in states if state[1])
        )
    return render(tuple(row[-1] for row in rows))
