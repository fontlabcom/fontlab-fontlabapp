# this_file: src/fontlabapp/studios/guide_studio/__init__.py
# SPDX-License-Identifier: Apache-2.0
"""Copy, edit, create and clear glyph guides inside FontLab."""

from typing import Any

from fontlabapp.studios import TabSpec, register
from fontlabapp.studios import tabs as registered

APP = "Guide Studio"
TAB_TITLES = ("Copy", "Edit", "Create", "Clear")


def _build(shell: Any, index: int) -> Any:
    from fontlabapp.fontui import identity_panel

    return identity_panel(
        "fontui.guide_studio", ("Copy", "Edit", "Create", "Clear")[index], shell
    )


if not registered(APP):
    for _index, _title in enumerate(TAB_TITLES):
        register(APP, TabSpec(_title, lambda shell, i=_index: _build(shell, i)))


def show(parent: Any = None, *, package: Any = None) -> Any:
    """Open the guide tools for the current selection."""
    from PythonQt import QtCore

    from fontlabapp.fontui import app_shell
    from fontlabapp.qt.help import set_help

    shell = app_shell(APP, tabs=registered(APP), parent=parent, package=package)
    try:
        shell.widget.setMinimumWidth(560)
        shell.status.setTextFormat(QtCore.Qt.PlainText)
        shell.set_about(
            "Guide Studio — FontLab App contributors. Apache-2.0.\n"
            "Perpendicular Guides adapted from Reset Type Studio. See NOTICE for licences."
        )

        def activate(index: int) -> None:
            if 0 <= index < len(TAB_TITLES):
                tab = shell.children[index]
                set_help(
                    shell.apply_button, tab.action, f"{tab.help} Undo with Edit > Undo."
                )
                tab.preview()
            else:
                shell.set_status("")

        shell.connect(shell.tabs.currentChanged, activate)
        activate(0)
        shell.show()
    except BaseException:
        shell.close()
        raise
    return shell


__all__ = ["APP", "TAB_TITLES", "show"]
