# this_file: src/fontlabapp/qt/polish.py
# SPDX-License-Identifier: Apache-2.0
"""Make a finished window look like a FontLab panel: ``polish(window)``.

``AppShell``, ``show_script_dialog`` and the owned dialogs of ``qt.widgets``
call it just before they show a window, so tools need not. It caps margins
and gaps, hides a heading that repeats the window title, uses FontLab's 11 px
panel text in large windows, keeps buttons and number fields as wide as their
content, and fits table rows and headers. It only changes looks: a widget
that refuses a setting is skipped with one warning per step, and the window still opens.
Calling it again is safe and treats controls that were added since.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from .compact import COMBO_MAX, MARGIN, SPACING, _cap_margins, _grows, _opted_out, _qt
from .help import _combo_help
from .properties import value

_LOG = logging.getLogger(__name__)
_WARNED: set[str] = set()

LARGE_WIDTH, LARGE_HEIGHT = 700, 600  # a window above either gets panel text
PANEL_TEXT = 11 / 13  # FontLab: 11 px in panels, 13 px in small dialogs
ROW_PADDING = 6  # table row height above the text line, px
COLUMN_MAX = 160  # widest column on open; longer texts elide
_BASE = "fontlab_polish_base"  # text size before polish; set only on large windows
_SEEN = "fontlab_polished"


def polish(window: Any) -> Any:
    """Apply the panel look to ``window`` and its children and return ``window``.

    For a deliberate first-column descending sort, call
    ``view.setProperty("fontlab_keep_sort_order", True)`` before the first polish.
    """
    _try(_polish, window)
    return window


def _polish(window: Any) -> None:
    gui = _qt().QtGui
    for step in (_layouts, _heading, _text_size):
        _try(step, window, gui)
    for kind, step in _CONTROLS:
        _try(_each, window, gui, kind, step)
    _try(_rows, window, gui)


def _try(step: Callable[..., Any], *args: Any) -> None:
    try:
        step(*args)
    except Exception as error:  # noqa: BLE001 - cosmetic; never stop a window opening
        name = step.__name__
        if name not in _WARNED:
            _WARNED.add(name)
            _LOG.warning("polish: %s skipped: %s", name, error)


def _each(window: Any, gui: Any, kind: str, step: Callable[[Any], None]) -> None:
    for widget in window.findChildren(getattr(gui, kind)):
        _try(step, widget)


def _layouts(window: Any, gui: Any) -> None:
    for layout in window.findChildren(gui.QLayout):
        _try(_layout, layout)


def _layout(layout: Any) -> None:
    if _opted_out(layout):
        return
    _cap_margins(layout, MARGIN)
    gap = value(layout, "spacing")
    # A grid or form reports -1 when its two gaps differ.
    if gap < 0 and hasattr(layout, "horizontalSpacing"):
        if value(layout, "horizontalSpacing") > MARGIN:
            layout.setHorizontalSpacing(SPACING)
        if value(layout, "verticalSpacing") > MARGIN:
            layout.setVerticalSpacing(SPACING)
    elif gap > MARGIN or gap < 0:
        layout.setSpacing(SPACING)


def _heading(window: Any, gui: Any) -> None:
    """Hide a large label that only repeats the window title."""
    title = str(value(window, "windowTitle")).strip()
    size = value(window, "font").pointSizeF()
    for label in window.findChildren(gui.QLabel) if title else ():
        if str(value(label, "text")).strip() == title and (
            value(label, "font").pointSizeF() > size * 1.1
        ):
            label.hide()


def _text_size(window: Any, gui: Any) -> None:
    """Panel text for large windows. The first call decides: smaller text shrinks the window."""
    base = window.property(_BASE)
    if base is None:
        size = value(window, "sizeHint")
        large = size.width() > LARGE_WIDTH or size.height() > LARGE_HEIGHT
        base = value(window, "font").pointSizeF() if large else 0.0
        window.setProperty(_BASE, base)
    if base <= 0:
        return
    _set_size(window, base)
    # FontLab's style sheet stops font inheritance, so each child is set.
    for child in window.findChildren(gui.QWidget):
        _try(_set_size, child, base)


def _set_size(widget: Any, base: float) -> None:
    font = value(widget, "font")
    if abs(font.pointSizeF() - base) < 0.05:
        font.setPointSizeF(round(base * PANEL_TEXT, 1))
        widget.setFont(font)


def _natural_width(widget: Any) -> None:
    """Stop a button or number field from stretching to the width of its row."""
    policy = _qt().QtGui.QSizePolicy
    current = value(widget, "sizePolicy")
    if current.horizontalPolicy() in (policy.Minimum, policy.Preferred):
        widget.setSizePolicy(policy.Maximum, current.verticalPolicy())
        _align_left(widget)


def _combo(box: Any) -> None:
    if value(box, "isEditable"):
        _combo_help(box)
        return
    kind = _qt().QtGui.QComboBox
    if value(box, "sizeAdjustPolicy") == kind.AdjustToContentsOnFirstShow:
        box.setSizeAdjustPolicy(kind.AdjustToContents)
        box.setMaximumWidth(min(value(box, "maximumWidth"), COMBO_MAX))
        _natural_width(box)


def _align_left(widget: Any) -> None:
    """A widget that may not grow would sit in the middle of a column; keep it left."""
    parent = value(widget, "parentWidget")
    root = None if parent is None else parent.layout()
    holder = None if root is None else _holder(root, widget)
    if holder is not None and not _horizontal(holder):
        qt = _qt().QtCore.Qt
        index = holder.indexOf(widget)
        if not int(
            getattr(
                holder.itemAt(index).alignment(),
                "value",
                holder.itemAt(index).alignment(),
            )
        ):
            holder.setAlignment(widget, qt.AlignLeft | qt.AlignVCenter)


def _holder(layout: Any, widget: Any) -> Any:
    if layout.indexOf(widget) >= 0:
        return layout
    for index in range(value(layout, "count")):
        inner = layout.itemAt(index).layout()
        found = None if inner is None else _holder(inner, widget)
        if found is not None:
            return found
    return None


def _horizontal(layout: Any) -> bool:
    return bool(layout.inherits("QHBoxLayout"))


def _rows(window: Any, gui: Any) -> None:
    for layout in window.findChildren(gui.QHBoxLayout):
        _try(_close_row, layout)


def _close_row(row: Any) -> None:
    """End a row of controls that cannot grow with a stretch, so they stay together at the left."""
    count = value(row, "count")
    for index in range(count):
        item = row.itemAt(index)
        held = item.widget()
        if row.stretch(index) or item.spacerItem() is not None:
            return
        if held is not None and held.inherits("QLabel") and value(held, "wordWrap"):
            return
        if held is not None and value(held, "isHidden"):
            continue
        if item.layout() is not None or _grows(item):
            return
    if count:
        row.addStretch(1)


def _table(view: Any) -> None:
    rows = view.verticalHeader()
    height = value(view, "font").pointSizeF() * 1.3 + ROW_PADDING
    if value(rows, "defaultSectionSize") > height:
        rows.setMinimumSectionSize(int(height))
        rows.setDefaultSectionSize(int(height))
    _header(view, view.horizontalHeader())


def _tree(view: Any) -> None:
    _header(view, view.header())


def _header(view: Any, header: Any) -> None:
    qt = _qt().QtCore.Qt
    header.setTextElideMode(qt.ElideRight)
    header.setDefaultAlignment(qt.AlignLeft | qt.AlignVCenter)
    model = view.model()
    for column in range(model.columnCount()):
        text = model.headerData(column, qt.Horizontal)
        if text and not model.headerData(column, qt.Horizontal, qt.ToolTipRole):
            model.setHeaderData(column, qt.Horizontal, text, qt.ToolTipRole)
    if not header.property(_SEEN):
        header.setProperty(_SEEN, True)
        _try(_ascending, view, header)
        fit_columns(view, untouched=True)


def _ascending(view: Any, header: Any) -> None:
    """Qt defaults to descending on column zero. Leave other sort choices alone."""
    qt = _qt().QtCore.Qt
    if (
        not view.property("fontlab_keep_sort_order")
        and value(view, "isSortingEnabled")
        and value(header, "sortIndicatorSection") == 0
        and value(header, "sortIndicatorOrder") == qt.DescendingOrder
    ):
        view.sortByColumn(0, qt.AscendingOrder)


def fit_columns(view: Any, *, untouched: bool = False) -> None:
    """Make each user-sized column as wide as its header and content, at most ``COLUMN_MAX``.

    ``untouched`` leaves the columns that the tool has already sized itself.
    """
    header = view.horizontalHeader() if view.inherits("QTableView") else view.header()
    interactive = _qt().QtGui.QHeaderView.Interactive
    for column in range(view.model().columnCount()):
        if untouched and header.sectionSize(column) != value(
            header, "defaultSectionSize"
        ):
            continue
        if header.sectionResizeMode(column) == interactive:
            width = max(
                header.sectionSizeHint(column), view.sizeHintForColumn(column) + 8
            )
            header.resizeSection(column, min(width, COLUMN_MAX))


_CONTROLS = (
    ("QTableView", _table),
    ("QTreeView", _tree),
    ("QPushButton", _natural_width),
    ("QAbstractSpinBox", _natural_width),
    ("QComboBox", _combo),
)


def focus_first(window: Any) -> None:
    """Give one control the keyboard focus, which F1 help needs, unless one has it."""
    try:
        held = window.focusWidget()
        if held is not None and not held.inherits("QTabBar"):  # Qt picks the tabs
            return
        gui = _qt().QtGui
        for kind in (
            gui.QLineEdit,
            gui.QAbstractSpinBox,
            gui.QComboBox,
            gui.QAbstractItemView,
            gui.QAbstractButton,
        ):
            for widget in window.findChildren(kind):
                if widget.isVisible() and value(widget, "isEnabled"):
                    widget.setFocus()
                    return
    except Exception as error:  # noqa: BLE001 - cosmetic; never stop a window opening
        _LOG.debug("focus_first: %s", error)


def set_primary(button: Any, primary: bool = True, *, root: Any = None) -> Any:
    """Make ``button`` the blue main button of its window; return ``button``.

    FontLab draws a push button blue when it is Qt's default button; its style
    takes the blue from the application palette, so both themes match. A window
    has one main button: the others turn gray. While the button is disabled it
    looks like any disabled button. In a ``QDialog`` Return also presses it;
    in other windows only the look changes. ``root`` limits "the others" to the
    buttons inside one widget, for a tool that is embedded in another window.
    Use a ``QPushButton``; Qt has no default state for a ``QToolButton``.
    """
    root = root if root is not None else value(button, "window")
    if root is not None:
        for other in root.findChildren(_qt().QtGui.QPushButton):
            other.setAutoDefault(False)  # or the focused button of a dialog turns blue
            other.setDefault(False)
    button.setDefault(bool(primary))
    return button


__all__ = ["fit_columns", "focus_first", "polish", "set_primary"]
