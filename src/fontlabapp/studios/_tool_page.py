# this_file: src/fontlabapp/studios/_tool_page.py
# SPDX-License-Identifier: Apache-2.0
"""Fly page pieces shared by the anchor and component tools.

What: ``SelectionInput`` is the left-area list of the glyphs a tab works on,
with "Use font selection"; ``TabText`` sends a tab's result line to the action
bar; ``MasterList`` and ``MasterTicks`` are ``MasterInput`` with the calls of
the combo box and tick table they replace.
Used by ``anchor_studio``, ``anchor_transfer``, ``mark_attachment``,
``component_audit`` and ``component_studio``.
"""

from collections.abc import Callable, Iterable
from typing import Any

from PythonQt import QtGui

from fontlabapp.fontui import owned_panel_type
from fontlabapp.qt.help import set_help
from fontlabapp.ui import MasterInput

Owned = owned_panel_type()

LISTED = 500  # a longer glyph list is cut; the caption gives the whole count


class SelectionInput(Owned):
    """The Font window glyphs a tab works on. The names are read, never typed."""

    def __init__(
        self,
        parent: Any,
        *,
        read: Callable[[], Any],
        on_current: Callable[[str], Any] | None = None,
        title: str = "Glyphs",
    ) -> None:
        super().__init__(parent)
        self.title, self.on_current = title, on_current
        self.caption = QtGui.QLabel(title, self.widget)
        self.view = QtGui.QListWidget(self.widget)
        self.view.setUniformItemSizes(True)
        self.view.setAccessibleName(f"{title} list")
        set_help(self.view, f"{title} list", "Click a glyph to see it in the preview.")
        self.button = QtGui.QPushButton("Use font selection", self.widget)
        self.button.setAccessibleName("Use font selection")
        set_help(
            self.button,
            "Use font selection",
            "Reads the glyphs that are selected in the Font window again.",
        )
        self.layout.addWidget(self.caption)
        self.layout.addWidget(self.view, 1)
        self.layout.addWidget(self.button)
        self.connect(self.button.clicked, lambda *args: read())
        self.connect(self.view.currentTextChanged, self._current)

    def set_names(self, names: Iterable[str]) -> None:
        names = [str(name) for name in names]
        blocked = self.view.blockSignals(True)
        try:
            self.view.clear()
            self.view.addItems(names[:LISTED])
        finally:
            self.view.blockSignals(blocked)
        self.caption.setText(f"{self.title} ({len(names)})" if names else self.title)

    def _current(self, name: Any) -> None:
        if name and self.on_current is not None:
            self.on_current(str(name))


class TabText:
    """A result line with the ``text``/``setText`` of a label, shown in the action bar.

    ``widget`` is the tab the text belongs to; the bar keeps one text per tab.
    """

    def __init__(self, shell: Any, widget: Any) -> None:
        self.shell, self.widget, self._text = shell, widget, ""

    def text(self) -> str:
        return self._text

    def setText(self, text: str) -> None:  # noqa: N802 - as a QLabel
        self._text = str(text)
        self.shell.set_status(self._text, self.widget)


class MasterList(MasterInput):
    """``MasterInput(mode="one or all")`` that also answers like the old combo box."""

    def __init__(self, parent: Any = None, **options: Any) -> None:
        super().__init__(parent, mode="one or all", **options)

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802 - as a QComboBox
        self.view.setCurrentRow(index)


class MasterTicks(MasterInput):
    """``MasterInput(mode="ticks")`` that also answers like the old tick table."""

    def __init__(self, parent: Any = None, **options: Any) -> None:
        super().__init__(parent, mode="ticks", **options)

    def ticked(self) -> list[int]:
        chosen = set(self.names())
        return [n for n, name in enumerate(self.all_names()) if name in chosen]

    def set_rows(self, rows: Iterable[tuple[str, ...]], checked: Iterable[bool]) -> None:
        """Replace the masters and their ticks, as the old tick table did."""
        names = [row[0] for row in rows]
        self.set_masters(names)
        self.tick([name for name, on in zip(names, checked) if on])

    def set_ticked(self, rows: Iterable[int]) -> None:
        names = self.all_names()
        self.tick([names[n] for n in rows if 0 <= n < len(names)])


__all__ = ["LISTED", "MasterList", "MasterTicks", "SelectionInput", "TabText"]
