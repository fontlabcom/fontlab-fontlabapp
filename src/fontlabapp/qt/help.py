# this_file: src/fontlabapp/qt/help.py
# SPDX-License-Identifier: Apache-2.0
"""F1 help (FontLab Quick Help) for the controls of our windows.

FontLab shows the ``statusTip`` of the control under the mouse when the user
presses F1, as Markdown in a balloon. ``set_help`` writes that text in
FontLab's own form (bold title, blank line, text) and a short ``toolTip``::

    from fontlabapp.qt.help import set_help
    set_help(self.apply_button, "Apply",
             "Writes the listed sidebearings to the ticked masters as one Undo step.")

Glyph names and other user data go through ``escape_help`` first.
``missing_help(window)`` lists the controls that still have no help; tests of
a tool assert that it is empty.
"""

from __future__ import annotations

import html
import logging
import re
from typing import Any

from .properties import value

_LOG = logging.getLogger(__name__)

CONTROLS = (
    "QAbstractButton",
    "QComboBox",
    "QLineEdit",
    "QAbstractSpinBox",
    "QSlider",
    "QAbstractItemView",
    "QPlainTextEdit",
    "QTextEdit",
)
#: Controls that carry their own text; a label beside them names something else.
_SELF_NAMED = ("QAbstractButton", "QLabel", "QTabWidget")
_MARKUP = str.maketrans({c: f"&#{ord(c)};" for c in "&<>*_|`[]#@\\~$"})
_FIRST_SENTENCE = re.compile(r"(.+?[.!?])(?:\s|$)", re.S)


def escape_help(text: Any) -> str:
    """User data (a glyph, master or file name) as literal text inside a help string."""
    return str(text).translate(_MARKUP)


def _plain(text: str) -> str:
    return " ".join(html.unescape(text.replace("**", "")).split())


def _check(title: str, text: str) -> tuple[str, str]:
    title, text = str(title).strip(), str(text).strip()
    if not title or not text:
        raise ValueError("Help needs a title and a text.")
    if "|" in title + text:
        raise ValueError("FontLab cuts help at '|'; use escape_help for user data.")
    if title.startswith("@") or text.startswith("@"):
        raise ValueError("Help must not start with '@'; FontLab reads that as a key.")
    if _plain(text).strip(" .:").casefold() == _plain(title).strip(" .:").casefold():
        raise ValueError(f"The help of {title!r} only repeats its name.")
    return title, text


def set_help(widget: Any, title: str, text: str, label: Any = None) -> Any:
    """Give ``widget`` (a QWidget or QAction) F1 help and a short tooltip; return it.

    The label of a field gets the same help: ``label`` when given, else its
    buddy label, else the QLabel directly before it in the same row.
    Raises ``ValueError`` for a text FontLab would cut or that says nothing.
    A widget that refuses the help is logged, so a window still opens.
    """
    title, text = _check(title, text)
    try:
        _apply(widget, title, text, label)
    except (AttributeError, RuntimeError, TypeError) as error:
        _LOG.debug("set_help: %r skipped: %s", title, error)
    return widget


def _apply(widget: Any, title: str, text: str, label: Any) -> None:
    tip = f"**{title}**\n\n{text}"
    found = _FIRST_SENTENCE.match(_plain(text))
    short = found.group(1) if found else _plain(text)
    if "<" in short:
        short = f"<qt>{html.escape(short)}</qt>"
    old = value(widget, "statusTip")
    targets = [widget, *_inner(widget)]
    if label is not None:
        targets.append(label)
    elif not _is(widget, _SELF_NAMED):
        targets += [
            found for found in _labels(widget) if value(found, "statusTip") in ("", old)
        ]
    for target in targets:
        target.setStatusTip(tip)
        target.setToolTip(short)


def _is(widget: Any, classes: tuple[str, ...]) -> bool:
    return any(widget.inherits(name) for name in classes)


def _inner(widget: Any) -> list[Any]:
    """Parts that take the mouse themselves: table headers and a combo's text field."""
    if widget.inherits("QTableView"):
        return [widget.horizontalHeader(), widget.verticalHeader()]
    if widget.inherits("QTreeView"):
        return [widget.header()]
    if widget.inherits("QComboBox"):
        edit = widget.lineEdit()
        return [] if edit is None else [edit]
    return []


def _same(left: Any, right: Any) -> bool:
    return left is right or bool(
        left is not None and right is not None and left == right
    )


def _labels(widget: Any) -> list[Any]:
    """The label of a field: its buddy, else the one directly before it in its row."""
    from .compact import _qt

    parent = value(widget, "parentWidget") if widget.inherits("QWidget") else None
    if parent is None:
        return []
    for label in parent.findChildren(_qt().QtGui.QLabel):
        if _same(label.buddy(), widget):
            return [label]
    root = parent.layout()
    before = None if root is None else _before(root, widget)
    named = before is not None and before.inherits("QLabel") and before.buddy() is None
    return [before] if named else []


def _before(layout: Any, widget: Any) -> Any:
    """The widget directly before ``widget`` in the row of ``layout`` that holds it."""
    if layout.inherits("QFormLayout"):
        label = layout.labelForField(widget)
        if label is not None:
            return label
    if layout.inherits("QGridLayout"):
        columns = layout.columnCount()
        for row in range(layout.rowCount()):
            last = None
            for column in range(columns):
                item = layout.itemAtPosition(row, column)
                held = None if item is None else item.widget()
                if held is None or _same(held, last):
                    continue
                if _same(held, widget):
                    return last
                last = held
    vertical = layout.inherits("QVBoxLayout")
    last = None
    for index in range(value(layout, "count")):
        item = layout.itemAt(index)
        inner, held = item.layout(), item.widget()
        if inner is not None:
            found = _before(inner, widget)
            if found is not None:
                return found
        elif _same(held, widget):
            return None if vertical or layout.inherits("QGridLayout") else last
        last = held
    return None


#: Controls that the shared panel bases build, by attribute name. ``{main}`` is the Apply text.
_PANEL = {
    "reload_button": "Reads the glyphs that are selected in the Font window now and lists what would change.",
    "selection_button": "Works on the glyphs that are selected in the Font window now.",
    "refresh_button": "Reads the same glyphs again, for example after you edited them in FontLab.",
    "close_button": "Closes this window. Changes that you did not apply are dropped.",
    "apply_button": "Writes the changes in the list to the font, as one Undo step.",
    "table": "What each glyph has now and what it would get. The font stays as it is until you press {main}.",
    "scope": "Changes only the master you are working on, or every master of the font.",
    "compatible": "Changes a glyph in all masters or in none, so that the masters can still interpolate.",
    "bases": "FontLab rebuilds automatic composites when their base glyph changes. Tick to edit such "
    "base glyphs too, then check the composites: their anchors and locks can change.",
}
_PANEL_TITLES = {"table": "Changes", "scope": "Masters"}
_PANEL_ALIASES = {"consent": "bases", "allow_auto": "bases"}


def panel_help(panel: Any) -> None:
    """Give the controls that every panel base shares their help; a refused one is skipped."""
    for name in (*_PANEL, *_PANEL_ALIASES):
        control = getattr(panel, name, None)
        if control is None:
            continue
        try:
            main = str(value(panel.apply_button, "text")).replace("&", "")
            title = _PANEL_TITLES.get(name) or str(value(control, "text")).replace(
                "&", ""
            )
        except (AttributeError, RuntimeError, TypeError) as error:
            _LOG.debug("panel_help: %s skipped: %s", name, error)
            continue
        title = title.strip() or name.replace("_", " ").capitalize()
        text = _PANEL[_PANEL_ALIASES.get(name, name)]
        set_help(control, title, text.replace("{main}", main or "Apply"))


def missing_help(root: Any) -> list[str]:
    """Controls under ``root`` a user can operate that have no F1 help: ``"QPushButton Apply"``.

    Hidden controls count (another mode or tab shows them). Qt's own inner
    parts (spin box fields, scroll bars, combo lists, tab scrollers) do not.
    """
    from .compact import _qt

    missing = []
    for child in root.findChildren(_qt().QtGui.QWidget):
        if not _is(child, CONTROLS) or _internal(child, root):
            continue
        if not str(value(child, "statusTip")).strip():
            missing.append(f"{_class(child)} {_name(child)}".strip())
    return missing


def _class(widget: Any) -> str:
    return str(widget.metaObject().className())


def _internal(widget: Any, root: Any) -> bool:
    if str(value(widget, "objectName")).startswith("qt_"):
        return True
    if widget.inherits("QHeaderView") or _class(widget) == "QTableCornerButton":
        return True
    parent = value(widget, "parentWidget")
    while parent is not None and not _same(parent, root):
        if _is(parent, ("QComboBox", "QTabBar", "QAbstractSpinBox", "QCalendarWidget")):
            return True
        parent = value(parent, "parentWidget")
    return False


def _name(widget: Any) -> str:
    text = value(widget, "text") if hasattr(widget, "text") else ""
    return str(text or value(widget, "accessibleName") or value(widget, "objectName"))


__all__ = ["escape_help", "missing_help", "set_help"]
