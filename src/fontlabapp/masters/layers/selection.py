# this_file: src/fontlabapp/masters/layers/selection.py
"""Read ordered native selected-layer occurrences without changing selection.

Use bound text-block slots rather than MCP's active-glyph-only editor reply.
Native9787 order, side effects and retained widget-wrapper identity still need
owned-host qualification; source and fake checks alone do not establish them.
"""

import warnings
from collections.abc import Callable
from dataclasses import dataclass, field
from time import monotonic
from typing import Any, Literal

from fontlabapp import _native
from fontlabapp.core import edit_guards, scripting
from fontlabapp.masters.background.mask import is_view
from fontlabapp.qt.safe import qt_list
from fontlabapp.core.scripting import (
    _require_selection_window,
    editable_layer,
    font_id,
    names_font_window_selection,
    presented_layer,
)


@dataclass(frozen=True)
class LayerOccurrence:
    """One selected slot; native handles retained, equality uses captured facts."""

    package: Any = field(compare=False)
    glyph: Any = field(compare=False)
    layer: Any = field(compare=False)
    block_id: int
    index: int
    package_id: int = field(init=False)
    glyph_id: int = field(init=False)
    layer_id: int = field(init=False)
    glyph_name: str = field(init=False)
    layer_name: str = field(init=False)
    geometry_view: bool = field(init=False)

    def __post_init__(self) -> None:
        for name, value in (
            ("package_id", int(self.package.id)),
            ("glyph_id", int(self.glyph.id)),
            ("layer_id", int(self.layer.id)),
            ("glyph_name", str(self.glyph.name)),
            ("layer_name", str(self.layer.name)),
            ("geometry_view", is_view(self.layer)),
        ):
            object.__setattr__(self, name, value)


def _geometry_view(item: LayerOccurrence) -> bool:
    return item.geometry_view if hasattr(item, "geometry_view") else is_view(item.layer)


def _require_foreground(occurrences: tuple[LayerOccurrence, ...]) -> None:
    """Name-based master lookup cannot address an embedded background."""
    if any(_geometry_view(item) for item in occurrences):
        raise ValueError("Select the foreground layer first.")
    # FontLab can report the foreground while the window shows the background.
    edit_guards.require_foreground()


@dataclass(frozen=True)
class LayerSelection:
    """Document context separate from occurrence selection; retain native owners."""

    context: tuple
    occurrences: tuple[LayerOccurrence, ...]
    carriers: tuple[Any, ...] = field(default=(), compare=False, repr=False)
    skipped: tuple[str, ...] = ()
    glyph_names: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Document:
    context: tuple
    package: Any
    blocks: tuple = ()
    carriers: tuple = ()


def _check(deadline: float) -> None:
    if monotonic() >= deadline:
        raise TimeoutError(
            "Selected-layer capture exceeded its deadline; no partial result."
        )


def _glyph_window(widget: Any) -> tuple:
    """Retain each known parent wrapper; never enumerate application widgets."""
    parents = []
    for _ in range(16):
        if widget is None:
            break
        parents.append(widget)
        if widget.inherits("GlyphWindow"):
            return tuple(parents)
        widget = widget.parentWidget()
    raise ValueError("Activate a Glyph window before reading editor layers.")


def _document(deadline: float) -> _Document:
    _check(deadline)
    workspace = _native("fontlab").flWorkspace.instance()
    package = workspace.currentPackage
    if package is None or package.isNull:
        raise ValueError("Open a font before reading selected layers.")
    base = (int(package.id), str(package.master))
    panel = workspace.activeFontPanel
    if panel is not None:
        _require_selection_window(base[0])
        # No id(panel): FontLab can give a new Python wrapper on every read.
        return _Document((*base, "font"), package, carriers=(panel,))
    canvas = workspace.getActiveCanvas()
    if canvas is None or canvas.isNull:
        raise ValueError("Activate a Glyph window before reading editor layers.")
    parents = _glyph_window(canvas.viewPort)
    blocks = tuple(qt_list(canvas.textBlocks))
    context = (*base, "editor", int(canvas.id), tuple(int(b.id) for b in blocks))
    _check(deadline)
    return _Document(context, package, blocks, (canvas, *parents, *blocks))


def _occurrence(
    package: Any, glyph: Any, layer: Any, block: int, index: int
) -> LayerOccurrence:
    if glyph is None or glyph.isNull or int(glyph.package.id) != int(package.id):
        raise ValueError("A selected glyph is missing or belongs to another font.")
    if layer is None or layer.isNull:
        raise ValueError(
            "A selected layer is missing; refresh after restoring the source."
        )
    return LayerOccurrence(package, glyph, layer, block, index)


def _font_rows(document: _Document, deadline: float) -> tuple[LayerOccurrence, ...]:
    package, rows = document.package, []
    names = names_font_window_selection(
        expected_fg_id=font_id(package), deadline=deadline
    )
    for index, name in enumerate(names):
        _check(deadline)
        glyph = package.findName(name)
        layer = None if glyph is None else glyph.findLayer(document.context[1])
        rows.append(_occurrence(package, glyph, layer, 0, index))
    return tuple(rows)


def _editor_rows(
    document: _Document, deadline: float, resolve: Callable
) -> tuple[tuple[LayerOccurrence, ...], tuple[str, ...], tuple[str, ...]]:
    rows, skipped, names = [], [], []
    for block in document.blocks:
        _check(deadline)
        for index in range(int(block.glyphsCount())):
            _check(deadline)
            info = block.getGlyphAt(index)
            if info is None or not (info.isSelected or info.isActive):
                continue
            glyph = info.glyph
            if glyph is None or glyph.isNull:
                raise ValueError("A selected editor slot has no glyph.")
            layer = resolve(info)
            if (layer is None or layer.isNull) and hasattr(info, "activeLayer"):
                if int(glyph.package.id) != int(document.package.id):
                    raise ValueError("A selected glyph belongs to another font.")
                skipped.append(str(glyph.name))
                names.append(skipped[-1])
                continue
            rows.append(
                _occurrence(document.package, glyph, layer, int(block.id), index)
            )
            names.append(rows[-1].glyph_name)
            _check(deadline)
    return tuple(rows), tuple(skipped), tuple(names)


def _read(deadline: float, resolve: Callable) -> LayerSelection:
    document = _document(deadline)
    if document.context[2] == "font":
        rows = _font_rows(document, deadline)
        skipped = ()
        names = tuple(row.glyph_name for row in rows)
    else:
        rows, skipped, names = _editor_rows(document, deadline, resolve)
    _check(deadline)
    return LayerSelection(document.context, rows, document.carriers, skipped, names)


def _report_skipped(skipped: tuple[str, ...], readable: bool) -> None:
    """Keep reports that return only rows explicit about missing presentations."""
    if not skipped:
        return
    names = ", ".join(skipped)
    if not readable:
        raise ValueError(
            f"No layer is displayed for the selected glyphs: {names}. "
            "Choose a layer or a location that matches a master."
        )
    message = f"Skipped {names} because no layer is displayed."
    try:
        _native("fontlab").MainWindow().statusBar().showMessage(message)
    except (AttributeError, RuntimeError):
        warnings.warn(message, stacklevel=2)


def capture(
    deadline: float,
    *,
    editing: bool | Literal["outline"] = False,
    names_only: bool = False,
) -> LayerSelection:
    """Return complete twice-read slot facts, or a diagnosed whole-call refusal.

    Reports name and skip slots without a displayed layer. Name-only readers
    use glyph_names in slot order, even when no selected layer is displayed.
    Writers pass ``editing=True`` to reject read-only slots on both reads.
    ``editing="outline"`` allows protected master references for outline
    selection only. Writers must skip locked layers and automatic owners.
    Font-window rows use the native selection on the current master.
    Qt modeless focus is ignored.
    No CurrentGlyph, selection/master writer, fgGlyph or fgPackage getter is used.
    Native calls cannot be preempted; checkpoints diagnose expiry on return.
    """
    resolve = editable_layer if editing else presented_layer
    if editing == "outline":
        resolve = _outline_reference
    second = _capture(deadline, resolve)
    if not names_only:
        _report_skipped(second.skipped, bool(second.occurrences))
    return second


def _outline_reference(info: Any) -> Any:
    """A protected master can supply selection indices, never a write target."""
    if not getattr(info, "isEditable", True):
        layer = presented_layer(info)
        if (
            layer is not None
            and not getattr(layer, "isNull", False)
            and getattr(layer, "isMasterLayer", False)
            and not getattr(getattr(info, "symbol", None), "hasLocation", False)
            and not getattr(layer, "isMaskLayer", False)
            and not getattr(layer, "isService", False)
            and not is_view(layer)
            and (
                layer.autoLayer
                or layer.isLocked
                # Permission to read, not a lock test: components count here too.
                or any(s.contentLocked for s in layer.shapes)
            )
        ):
            return layer
    return editable_layer(info)


def _outline_selection(deadline: float | None = None) -> LayerSelection:
    """Resolve the selected slots once for all panels in the current action."""
    reads = scripting._selection_reads
    if reads is not None and "outline" in reads:
        return reads["outline"]
    selected = capture(monotonic() + 2 if deadline is None else deadline, editing="outline")
    if reads is not None:
        reads["outline"] = selected
    return selected


def _editor_occurrences() -> tuple[LayerOccurrence, ...]:
    """Only a Glyph window can present an embedded background."""
    workspace = getattr(_native("fontlab"), "flWorkspace", None)
    if workspace and getattr(workspace.instance(), "activeFontPanel", None) is not None:
        return ()
    return _outline_selection().occurrences


@scripting._selection_action()
def _capture(deadline: float, resolve: Callable) -> LayerSelection:
    """Fence both reads using the same operation-specific slot resolver."""
    first, second = _read(deadline, resolve), _read(deadline, resolve)
    if first != second or second.context != _document(deadline).context:
        raise ValueError(
            "Selected layers or their font/master/document changed; refresh."
        )
    _check(deadline)
    return second


def document_context(deadline: float) -> tuple:
    """Read parent/view context without resolving a changed selected glyph."""
    return _document(deadline).context
