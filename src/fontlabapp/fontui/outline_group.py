# this_file: src/fontlabapp/fontui/outline_group.py
# SPDX-License-Identifier: Apache-2.0
"""Group related outline operations without sharing their previews or settings."""

from typing import Any

from PythonQt import QtGui

from fontlabapp.qt.help import set_help
from fontlabapp.qt.properties import value


def group(shell: Any, choices: list[tuple[str, Any]], help: str) -> Any:
    """Bind the shell footer to the visible operation whenever the designer switches."""
    page = QtGui.QWidget(shell.widget)
    layout = QtGui.QVBoxLayout(page)
    line = QtGui.QHBoxLayout()
    layout.addLayout(line)
    label = QtGui.QLabel("Action", page)
    line.addWidget(label)
    box = QtGui.QComboBox(page)
    box.setAccessibleName("Action")
    box.setObjectName("operation")
    line.addWidget(box)
    line.addStretch(1)
    set_help(box, "Action", help, label=label)
    stack = QtGui.QStackedWidget(page)
    layout.addWidget(stack, 1)
    for title, task in choices:
        box.addItem(title)
        shell.embed(task)
        task.widget.layout().setContentsMargins(0, 0, 0, 0)
        stack.addWidget(task.widget)

    def choose(*args: Any) -> None:
        index = value(box, "currentIndex")
        stack.setCurrentIndex(index)
        choices[index][1].bind_actions(page)

    shell.connect(box.currentIndexChanged, choose)
    choose()
    return page
