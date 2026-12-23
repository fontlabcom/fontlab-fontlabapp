# this_file: src/fontlabapp/fontui/outline_group.py
# SPDX-License-Identifier: Apache-2.0
"""Group related outline operations without sharing their previews or settings."""

from typing import Any

from PythonQt import QtGui

from fontlabapp.qt.compact import MARGIN
from fontlabapp.qt.help import set_help
from fontlabapp.qt.polish import polish
from fontlabapp.qt.properties import value

from .lifecycle import Owned


class OutlineGroup(Owned):
    """One tab with an Action list; each action has its own page, settings and preview.

    To the fly it looks like a ``FlyPage``: ``areas`` and ``show_extras`` pass
    on to the page of the chosen action. A task without a page works too.
    """

    def __init__(self, shell: Any, choices: list[tuple[str, Any]], help: str) -> None:
        super().__init__(shell.widget)
        self.shell, self.tasks = shell, [task for _, task in choices]
        self.on_areas_changed: Any = None
        self.on_shown: Any = None
        self.head = QtGui.QWidget(self.widget)
        line = QtGui.QHBoxLayout(self.head)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(MARGIN)
        label = QtGui.QLabel("Action", self.head)
        self.box = QtGui.QComboBox(self.head)
        self.box.setAccessibleName("Action")
        self.box.setObjectName("operation")
        line.addWidget(label)
        line.addWidget(self.box)
        line.addStretch(1)
        set_help(self.box, "Action", help, label=label)
        self.stack = QtGui.QStackedWidget(self.widget)
        self.layout.addWidget(self.head)
        self.layout.addWidget(self.stack, 1)
        for title, task in choices:
            self.box.addItem(title)
            shell.embed(task if hasattr(task, "as_tab_page") else task.page)
            task.widget.layout().setContentsMargins(0, 0, 0, 0)
            self.stack.addWidget(task.widget)
        self.connect(self.box.currentIndexChanged, lambda *args: self.choose())
        self.choose()

    @property
    def page(self) -> Any:
        """The ``FlyPage`` of the chosen action, or None."""
        task = self.tasks[value(self.box, "currentIndex")]
        return getattr(task, "page", None)

    @property
    def areas(self) -> dict[str, Any]:
        return {} if self.page is None else self.page.areas

    def share_width(self, width: int) -> None:
        for task in self.tasks:
            if getattr(task, "page", None) is not None:
                task.page.share_width(width)

    def show_extras(self, shown: bool) -> None:
        for task in self.tasks:
            if getattr(task, "page", None) is not None:
                task.page.show_extras(shown)

    def choose(self) -> None:
        """Bind the bar to the chosen action and keep the widths the user gave the areas."""
        old = value(self.stack, "currentIndex")
        index = value(self.box, "currentIndex")
        before, page = getattr(self.tasks[old], "page", None), self.page
        self.stack.setCurrentIndex(index)
        if page is not None:
            focus = bool(value(self.box, "hasFocus"))
            page.process.insertWidget(0, self.head)  # the list is part of the settings
            self.head.show()
            if value(self.shell.widget, "isVisible"):
                polish(self.shell.widget)  # the new parent has another text size
            if focus:
                self.box.setFocus()
            if before is not None and before is not page:
                page.splitter.setSizes(before.splitter.sizes())
        self.tasks[index].bind_actions(self.widget)
        if self.on_areas_changed is not None:
            self.on_areas_changed()


def group(shell: Any, choices: list[tuple[str, Any]], help: str) -> Any:
    """The root widget of an ``OutlineGroup``; the shell owns the group once it adds the tab."""
    return OutlineGroup(shell, choices, help).widget


def discard_button(shell: Any) -> Any:
    """The bar button that drops the accepted preview of the action in front; one for all."""
    if getattr(shell, "discard_button", None) is not None:
        return shell.discard_button
    shell.task_of_page = {}
    button = shell.discard_button = QtGui.QPushButton("Discard Preview", shell.widget)
    set_help(
        button,
        "Discard Preview",
        "Clears the preview for this action. Its settings and the font stay unchanged.",
    )
    shell.connect(
        button.clicked,
        lambda *args: shell.task_of_page[value(shell.tabs, "currentWidget")].discard(),
    )
    return button
