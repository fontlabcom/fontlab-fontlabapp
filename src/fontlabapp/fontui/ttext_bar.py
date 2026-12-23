# this_file: src/fontlabapp/fontui/ttext_bar.py
# SPDX-License-Identifier: Apache-2.0
"""The row below a ``TText`` preview: its text, its masters and what it draws.

What: a text field, a list of masters and the View menu. In glyph mode the row
shows the glyph, its layer and its size in place of the field and the list.
Why: every script gets the same preview controls; none builds its own.
Used by ``fly.FlyWidget.set_preview``. Import it only where a preview exists.
"""

from dataclasses import replace
from typing import Any

from PythonQt import QtCore, QtGui

from ..qt.help import set_help
from ..qt.properties import value
from ._text_field import text_field
from .hinting import package_of
from .lifecycle import Owned
from .ttext_model import Line

CURRENT, EACH = "Current master", "All masters"
_FILLS = (("solid", "Filled"), ("tint", "Light fill"), ("none", "No fill"))
_OUTLINES = (
    ("none", "No outline"),
    ("same", "Outline"),
    ("master", "Outline in master colors"),
    ("contour", "Outline in contour colors"),
)
_DETAILS = (
    ("nodes", "Nodes"),
    ("handles", "Handles"),
    ("anchors", "Anchors"),
    ("guides", "Guides"),
    ("metrics", "Metric lines"),
    ("sidebearings", "Sidebearings"),
    ("kerning", "Kerning marks"),
    ("labels", "Labels"),
)


class TTextBar(Owned):
    """Controls of ``view``; they follow what a script changes in the view."""

    def __init__(self, view: Any, parent: Any = None):
        super().__init__(parent)
        self.layout.setContentsMargins(0, 0, 0, 0)  # the row of the fly has the margin
        self.view = view
        self._syncing = False
        self.row = QtGui.QHBoxLayout()
        self.layout.addLayout(self.row)
        self.readout = view.readout
        self.field = text_field(self.widget)
        self.field.setPlaceholderText("Text or /glyph names")
        self.masters = QtGui.QComboBox(self.widget)
        self.menu_button = QtGui.QPushButton("View", self.widget)
        for control, title, text in (
            (
                self.field,
                "Text",
                "The text of the preview. Write a glyph name after a slash, "
                "such as /a.sc, and its master after @, such as /a@Bold.",
            ),
            (
                self.masters,
                "Masters",
                "The master of the text. All masters shows one line for each master.",
            ),
            (self.menu_button, "View", "Choose what the preview draws."),
            (
                self.readout,
                "Point",
                "The position and type of the point under the pointer or the selected point.",
            ),
        ):
            control.setAccessibleName(title)
            set_help(control, title, text)
        self.row.addWidget(self.readout, 1)
        self.row.addWidget(self.field, 1)
        self.row.addWidget(self.masters)
        self.row.addWidget(self.menu_button, 0, QtCore.Qt.AlignRight)
        self.layout.addWidget(view.diagnostic)  # a line only when there is something to say
        self._build_menu()
        self.connect(self.field.textEdited, lambda *args: self._typed())
        self.connect(self.masters.activated, lambda *args: self._chosen())
        view.on_view_changed(self.sync)
        self.sync()

    def _build_menu(self) -> None:
        self.menu = QtGui.QMenu(self.widget)
        self.actions: dict[tuple[str, Any], Any] = {}
        for field, choices in (("fill", _FILLS), ("outline", _OUTLINES)):
            group = QtGui.QActionGroup(self.menu)
            for key, title in choices:
                action = self._action(field, key, title)
                group.addAction(action)
            self.menu.addSeparator()
        for field, title in _DETAILS:
            self._action(field, None, title)
        self.menu_button.setMenu(self.menu)

    def _action(self, field: str, key: str | None, title: str) -> Any:
        action = self.menu.addAction(title)
        action.setCheckable(True)
        self.connect(
            action.triggered,
            lambda *args: self.view.set_style(
                **{field: bool(value(action, "isChecked")) if key is None else key}
            ),
        )
        self.actions[field, key] = action
        return action

    def _known(self) -> list[str]:
        """The masters; every layer name when the font is not open in FontLab."""
        package = package_of(self.view.font)
        names = package.masters if package else self.view.lines_model.known_layers()
        return [str(name) for name in names]

    def _typed(self) -> None:
        if not self._syncing:
            self.view.text_control.setText(value(self.field, "text"))

    def _chosen(self) -> None:
        """Show the text on the chosen master, or on each of them.

        Each different text stays, once for each chosen master.
        """
        if self._syncing:
            return
        lines = self.view.lines_model.lines
        texts = dict.fromkeys(line.text for line in lines)
        if len(texts) != len(lines) or not lines:  # the same text on several masters
            lines = [Line(text) for text in texts or [str(value(self.field, "text"))]]
        chosen = str(value(self.masters, "currentText"))
        if chosen == EACH:
            layers = self._known()
        else:
            layers = [None if chosen == CURRENT else chosen]
        self.view.set_lines(
            [replace(line, layer=name, layers=()) for line in lines for name in layers]
        )

    def sync(self) -> None:
        """Show the state of the view without changing it."""
        if self.closed or self._syncing:
            return
        self._syncing = True
        try:
            text_mode = self.view.mode == "text"
            told = bool(value(self.readout, "text"))
            self.readout.setVisible(told and not text_mode)
            self.field.setVisible(text_mode)
            self.masters.setVisible(text_mode)
            if text_mode:
                self._sync_text()
            style = self.view.style
            for (field, key), action in self.actions.items():
                now = getattr(style, field)
                action.setChecked(bool(now) if key is None else now == key)
        finally:
            self._syncing = False

    def _sync_text(self) -> None:
        text = str(value(self.view.text_control, "text"))
        if str(value(self.field, "text")) != text:
            self.field.setText(text)
        names = self._known()
        items = [CURRENT, *([EACH] if len(names) > 1 else []), *names]
        shown = [self.masters.itemText(i) for i in range(value(self.masters, "count"))]
        if shown != items:
            self.masters.clear()
            self.masters.addItems(items)
        layers = [line.layer for line in self.view.lines_model.lines]
        if len(set(layers)) <= 1:
            wanted = (layers[0] if layers else None) or CURRENT
        else:
            wanted = EACH if set(layers) == set(names) else ""
        self.masters.setCurrentIndex(items.index(wanted) if wanted in items else -1)
