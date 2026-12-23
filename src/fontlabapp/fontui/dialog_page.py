# this_file: src/fontlabapp/fontui/dialog_page.py
# SPDX-License-Identifier: Apache-2.0
"""DialogPage: a ``FlyPage`` for a task that is written as a ``QDialog``.

What: the older tasks build their controls in a ``QDialog`` and keep their own
scan, plan and write. ``DialogPage(dialog)`` is their only layout: the task puts
its controls in ``inputs``, ``process`` and ``extras`` as every Fly page does.
The status text and the Refresh, Close and main buttons of the task stay as
hidden parts, because the task sets and enables them; the action bar shows them.
Why the page stays inside the dialog: the host compares every control below the
dialog before it applies, so no control may leave it.
Used by the task dialogs of ``fontui.identity_tools``.
"""

from collections.abc import Callable, Sequence
from typing import Any

from PythonQt import QtGui

from ..qt.help import set_help
from ..qt.properties import value
from .fly_page import FlyPage

#: Set on a view whose current row only chooses the glyph in the preview. The
#: host then leaves its selection out of the accepted plan.
VIEW_ONLY = "fontlab_view_only"


class StatusText(QtGui.QLabel):
    """The status text of a task; ``on_text`` passes each new text to the action bar."""

    on_text: Callable[[str], Any] | None = None

    def setText(self, text: str) -> None:  # noqa: N802 - Qt name
        QtGui.QLabel.setText(self, text)  # PythonQt: super() lacks the Qt slots
        if self.on_text is not None:
            self.on_text(text)


class DialogPage(FlyPage):
    """The page of ``dialog``; it also gives the dialog its status and hidden buttons."""

    def __init__(self, dialog: Any):
        super().__init__(dialog)
        self._counts: tuple[Any, Any] | None = None
        self.on_glyph: Callable[[str], Any] = lambda name: None
        root = QtGui.QVBoxLayout(dialog)
        root.setContentsMargins(0, 0, 0, 0)
        self.layout.setContentsMargins(0, 0, 0, 0)  # the tab page has the margin
        root.addWidget(self.widget)
        dialog.page = self
        self.status = dialog.status = StatusText(dialog)
        self.status.hide()
        for name, text, help in (
            ("reload_button", "Refresh", "Reads the font again."),
            ("close_button", "Close", "Closes the window."),
            ("apply_button", "Apply", "Runs the main action."),
        ):
            button = set_help(QtGui.QPushButton(text, dialog), text, help)
            button.setAutoDefault(False)
            button.hide()
            setattr(dialog, name, button)

    def view_only(self, view: Any) -> Any:
        """Let the user pick a row of ``view`` to see its glyph; the plan ignores the pick."""
        view.setSelectionMode(QtGui.QAbstractItemView.SingleSelection)
        # Without this, ``selectRow`` does nothing in a single-selection table.
        view.setSelectionBehavior(QtGui.QAbstractItemView.SelectRows)
        view.setProperty(VIEW_ONLY, True)
        return view

    def add_names(self, title: str, help: str) -> Any:
        """A read-only list of glyph names in ``inputs``; a click shows the glyph."""
        view = self.view_only(QtGui.QListWidget(self.widget))
        view.setUniformItemSizes(True)
        view.setAccessibleName(title)
        set_help(view, title, help)
        self.connect(
            view.currentTextChanged, lambda name: self.on_glyph(str(name)) if name else None
        )
        self.inputs.addWidget(view, 1)
        return view

    def add_selection(self) -> Any:
        """``add_names`` for tools that work on the Font window selection, with its count."""
        caption = QtGui.QLabel("Selected glyphs (0)", self.widget)
        self.inputs.addWidget(caption)
        view = self.add_names(
            "Selected glyphs",
            "The glyphs that were selected in the Font window at the last Refresh. Click one to see it in the preview.",
        )
        self._counts = (view, caption)
        return view

    def glyph(self, view: Any) -> str:
        """The clicked name of an ``add_names`` list, or its first one, or ``""``."""
        item = view.currentItem() or view.item(0)
        return "" if item is None else str(value(item, "text"))

    def show_names(self, view: Any, names: Sequence[str]) -> None:
        """Fill a list of ``add_names``; filling it does not change the preview."""
        blocked = view.blockSignals(True)
        try:
            view.clear()
            view.addItems(list(names))
        finally:
            view.blockSignals(blocked)
        if self._counts and self._counts[0] is view:
            self._counts[1].setText(f"Selected glyphs ({len(names)})")
