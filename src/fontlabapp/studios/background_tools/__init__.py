# this_file: src/fontlabapp/studios/background_tools/__init__.py
# SPDX-License-Identifier: Apache-2.0
"""Preview outline copies, selected contours and background transforms in FontLab."""

from typing import Any

from fontlabapp.studios import TabSpec, register
from fontlabapp.studios import tabs as registered

APP = "Background Tools"
TAB_TITLES = ("Copy to background", "Selection to all glyphs", "Transform")


def _build(shell: Any, index: int) -> Any:
    from fontlabapp.fontui import identity_panel

    return identity_panel(
        "fontui.background_tools", ("Copy", "Selection", "Transform")[index], shell
    )


if not registered(APP):
    for _index, _title in enumerate(TAB_TITLES):
        register(APP, TabSpec(_title, lambda shell, i=_index: _build(shell, i)))


def show(parent: Any = None, *, package: Any = None) -> Any:
    """Open Background Tools and preview the current selection."""
    from PythonQt import QtCore

    from fontlabapp.fontui import app_shell

    shell = app_shell(APP, tabs=registered(APP), parent=parent, package=package)
    try:
        shell.big = False  # a small tool: the window fits its controls
        shell.status.setTextFormat(QtCore.Qt.PlainText)
        shell.set_about(
            "Background Tools — FontLab App contributors. Apache-2.0.\n"
            "Based on the FontLab Copy Outline to Mask sample and "
            "Pedro Arilla’s Glyphs background scripts (Apache-2.0)."
        )

        def activate(index: int) -> None:
            if 0 <= index < len(TAB_TITLES):
                shell.children[index].activate()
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
