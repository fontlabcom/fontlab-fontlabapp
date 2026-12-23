# this_file: src/fontlabapp/qt/compact.py
"""Compact, native-like layout metrics for script dialogs and palettes.

FontLab's own panels (Proteus ``.ui`` files) use 0-8 px margins and 0-4 px
spacing; Qt's style defaults (about 11-20 px on macOS) waste space. A
standalone script needs one line (scripts import through ``fly.ap``; code
inside fontlabapp may use ``fontlabapp.ui``, which re-exports the same names)::

    from fly.ap.qt.compact import compact_dialog
    dialog, layout = compact_dialog("My tool")

An existing window can be tightened in place with ``compact(widget)``.
Glyph views go frameless into the top or right half with ``split_view``.
Colours are not set here: widgets keep the host QPalette, so the light and
dark FontLab themes both apply.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from .properties import value
from .safe import qt_list

_LOG = logging.getLogger(__name__)

MARGIN = 6  # outer margin of a dialog or palette, px (Proteus panels: 4-8)
SPACING = 4  # gap between controls, px (Proteus panels: 0-4)
COMBO_MAX = 300
SIDES = ("top", "right")
_HOST_PROPERTY = (
    "fontlab_compact_host"  # set on a widget whose layout supplies the 6 px outer inset
)
_ROOT_PROPERTY = "fontlab_owned_root"  # set on the root widget of an ``Owned`` window


def _mark_host(widget: Any) -> None:
    """Record that ``widget``'s layout already insets its children (best effort, cosmetic)."""
    try:
        widget.setProperty(_HOST_PROPERTY, True)
    except Exception:  # noqa: BLE001 - a wrapper without dynamic properties just skips the mark
        _LOG.debug("_mark_host: %r takes no dynamic property", widget)


def _mark_root(widget: Any) -> None:
    """Record that ``widget`` is the root of an ``Owned`` window (best effort, cosmetic)."""
    try:
        widget.setProperty(_ROOT_PROPERTY, True)
    except Exception:  # noqa: BLE001 - a wrapper without dynamic properties just skips the mark
        _LOG.debug("mark_root: %r takes no dynamic property", widget)


def _is_host(widget: Any) -> bool:
    """True when ``widget`` was marked by ``compact_layout``/``compact`` as supplying the outer inset."""
    try:
        return bool(widget.property(_HOST_PROPERTY))
    except Exception:  # noqa: BLE001
        return False


def compact_layout(layout: Any, margin: int = MARGIN, spacing: int = SPACING) -> Any:
    """Set ``layout``'s margins to ``margin`` and its spacing to ``spacing``.

    An object without the Qt layout setters (a partial wrapper) is returned
    unchanged with a logged warning, not an exception: compaction is cosmetic
    and must not stop a window from opening, but a missing setter must not go
    unseen either. FontLab 9.1.9813 wraps both setters (issue 253 native check).
    """
    margins = getattr(layout, "setContentsMargins", None)
    spacing_setter = getattr(layout, "setSpacing", None)
    if margins is None or spacing_setter is None:
        _LOG.warning(
            "compact_layout: %r lacks setContentsMargins/setSpacing; left unchanged",
            layout,
        )
        return layout
    margins(margin, margin, margin, margin)
    spacing_setter(spacing)
    if margin > 0:
        owner = getattr(layout, "parentWidget", None)
        owner = owner() if callable(owner) else None
        if owner is not None:
            _mark_host(owner)
    return layout


def compact(widget: Any, margin: int = MARGIN, spacing: int = SPACING) -> Any:
    """Tighten every layout under ``widget``: its own layout gets ``margin``.

    Nested layouts keep zero margins and get ``spacing``. Layouts inside
    child widgets (group boxes, tabs) get ``spacing`` and their own margin
    only when it is larger than ``margin``. Returns ``widget``.
    """
    own = widget.layout()
    if own is not None:
        compact_layout(own, margin, spacing)
        _flatten_embedded_roots(widget)
    qt = _qt()
    for layout in widget.findChildren(qt.QtGui.QLayout):
        if own is not None and _same(layout, own):
            continue
        if _opted_out(layout):
            continue
        layout.setSpacing(spacing)
        if _parent_is_layout(layout):
            continue
        _cap_margins(layout, margin)
    return widget


def _flatten_embedded_roots(widget: Any) -> None:
    """Give ``Owned`` roots built directly inside ``widget`` margin 0: ``widget``'s layout is their inset."""
    for child in widget.findChildren(_qt().QtGui.QWidget):
        try:
            direct = child.parentWidget() is widget or _same(
                child.parentWidget(), widget
            )
            if direct and child.property(_ROOT_PROPERTY) and child.layout() is not None:
                child.layout().setContentsMargins(0, 0, 0, 0)
        except Exception:  # noqa: BLE001 - cosmetic; never stop a window opening
            _LOG.debug("compact: could not flatten %r", child)


def _compact_tab_page(page: Any) -> None:
    """Make a plain tab-page wrapper carry the tab inset; wrappers and ``Owned`` roots inside it add none."""
    layout = page.layout() if callable(getattr(page, "layout", None)) else None
    if layout is None:
        return
    compact_layout(layout)
    _flatten_wrappers(page)


def _flatten_wrappers(widget: Any) -> None:
    for child in widget.findChildren(_qt().QtGui.QWidget):
        try:
            if child.parentWidget() is not widget and not _same(
                child.parentWidget(), widget
            ):
                continue
            inner = child.layout()
            if inner is None:
                continue
            if child.property(_ROOT_PROPERTY):
                inner.setContentsMargins(0, 0, 0, 0)
            elif type(child) is _qt().QtGui.QWidget:
                compact_layout(inner, 0)
                _flatten_wrappers(child)
        except Exception:  # noqa: BLE001 - cosmetic; never stop a window opening
            _LOG.debug("compact: could not flatten %r", child)


def _same(left: Any, right: Any) -> bool:
    try:
        return bool(left == right)
    except Exception:  # noqa: BLE001 - wrapper comparison is optional
        return left is right


def panel_root(dialog: Any, color: str = "") -> tuple[Any, Any]:
    """The root layout of a small tool window and its first line, a wrapped muted note.

    No heading: the title bar already names the tool.
    """
    gui = _qt().QtGui
    root = gui.QVBoxLayout(dialog)
    root.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
    root.setSpacing(SPACING)
    note = gui.QLabel()
    note.setWordWrap(True)
    if color:
        note.setStyleSheet(f"color: {color};")
    root.addWidget(note)
    return root, note


def _grows(item: Any) -> bool:
    held = item.widget()
    if held is not None and value(held, "maximumWidth") <= COMBO_MAX:
        return False
    found = item.expandingDirections()
    return bool(int(getattr(found, "value", found)) & 1)  # 1 = Qt.Horizontal


def _pack_form(grid: Any) -> None:
    """Let text fields grow, otherwise give spare width to an empty trailing column."""
    if not hasattr(grid, "itemAt"):
        return
    count = value(grid, "count")
    if count and not any(_grows(grid.itemAt(i)) for i in range(count)):
        grid.setColumnStretch(grid.columnCount(), 1)


def panel_footer(status: Any, secondary: Sequence[Any], main: Any, close: Any) -> Any:
    """One row: other buttons left, the status text, then the main action and Close at the right."""
    row = _qt().QtGui.QHBoxLayout()
    row.setSpacing(SPACING)
    for button in secondary:
        row.addWidget(button)
    row.addWidget(status, 1)
    row.addWidget(main)
    row.addWidget(close)
    return row


def _opted_out(layout: Any) -> bool:
    """True for the root layout of an ``Owned`` built with ``compact=False``: it keeps Qt defaults."""
    try:
        owner = layout.parentWidget()
        ref = getattr(owner, "_owner_ref", None)
        window = ref() if callable(ref) else None
        return window is not None and window._compact is False
    except Exception:  # noqa: BLE001
        return False


def _parent_is_layout(layout: Any) -> bool:
    parent = layout.parent()
    return parent is not None and hasattr(parent, "addItem")


def _cap_margins(layout: Any, margin: int) -> None:
    margins = layout.contentsMargins()
    sides = [_side(margins, name) for name in ("left", "top", "right", "bottom")]
    if any(side > margin for side in sides):
        layout.setContentsMargins(*[min(side, margin) for side in sides])


def _side(margins: Any, name: str) -> int:
    found = getattr(margins, name)
    return int(found() if callable(found) else found)


def frameless(view: Any) -> Any:
    """Drop the frame of a scroll area or graphics view; other widgets pass."""
    if hasattr(view, "setFrameShape"):
        view.setFrameShape(_qt().QtGui.QFrame.NoFrame)
    return view


def split_view(layout: Any, view: Any, controls: Any, side: str = "top") -> Any:
    """Put ``view`` frameless in the top or right half of ``layout``.

    ``layout`` is the window's outer box layout; it gets zero margins so the
    view reaches the window edges. ``controls`` (a widget with a compact
    layout, see ``controls_box``) goes below or to the left. The view takes
    all extra space. Returns ``layout``.
    """
    if side not in SIDES:
        raise ValueError(f"side must be one of {SIDES}, not {side!r}")
    compact_layout(layout, 0, 0)
    frameless(view)
    if side == "top":
        layout.addWidget(view, 1)
        layout.addWidget(controls)
        return layout
    row = _qt().QtGui.QHBoxLayout()
    compact_layout(row, 0, 0)
    row.addWidget(controls)
    row.addWidget(view, 1)
    layout.addLayout(row, 1)
    return layout


def controls_box(parent: Any) -> tuple[Any, Any]:
    """Return ``(widget, layout)``: a child of ``parent`` with a compact column."""
    gui = _qt().QtGui
    widget = gui.QWidget(parent)
    return widget, compact_layout(gui.QVBoxLayout(widget))


def compact_dialog(title: str = "", parent: Any = None) -> tuple[Any, Any]:
    """Return ``(dialog, layout)``: a modeless QDialog with compact metrics.

    ``parent`` defaults to FontLab's main window when it can be found, so the
    dialog stays above it. Add widgets to ``layout`` and call ``dialog.show()``.
    """
    gui = _qt().QtGui
    dialog = gui.QDialog(_main_window() if parent is None else parent)
    dialog.setWindowTitle(title)
    dialog.setModal(False)
    return dialog, compact_layout(gui.QVBoxLayout(dialog))


def _main_window() -> Any:
    app = _qt().QtGui.QApplication.instance()
    if app is None:
        return None
    for widget in qt_list(app.topLevelWidgets):
        if widget.inherits("QMainWindow"):
            return widget
    return None


def _qt() -> Any:
    from fontlabapp import _native

    return _native("PythonQt")
