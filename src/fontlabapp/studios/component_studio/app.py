# this_file: src/fontlabapp/studios/component_studio/app.py
# SPDX-License-Identifier: Apache-2.0
"""Component Studio window assembly: shell, shared ``Tool`` state and the TGlyph preview."""

from typing import Any

import fontlabapp.fontui as fontui
from fontlabapp.qt.help import set_help
from fontlabapp.studios import TabSpec, tabs

from .._kerning import Tool
from . import APP, register_tabs

ATTRIBUTE = "component_studio_tool"


def tool_for(shell: Any) -> Tool:
    """The ``Tool`` of ``shell``, created on first use."""
    tool = getattr(shell, ATTRIBUTE, None)
    if tool is None:
        tool = Tool(shell, APP)
        setattr(shell, ATTRIBUTE, tool)
    return tool


def show(
    parent: Any = None, *, package: Any = None, font: Any = None, preview: Any = None
) -> Any:
    """Open Component Studio for the current font; return the shell.

    ``package``/``font`` are getters and ``preview`` a factory ``(shell, tool)``
    (tests inject them); by default the live package, Fontport font and an
    embedded control-less TGlyph are used.
    """
    shell = fontui.app_shell(APP, "tglyph", parent=parent, package=package)
    try:
        tool = Tool(shell, APP, font=font)
        setattr(shell, ATTRIBUTE, tool)
        tool.preview = (preview or glyph_preview)(shell, tool)
        if tool.preview is not None:
            shell.set_preview(tool.preview)
        register_tabs()
        _add_tabs(shell, tool)
        shell.set_about(
            "Component Studio — FontLab App contributors (Apache-2.0)\n"
            "Component recipes after Simon Cozens (MIT). Decomposition and locations after "
            "Fernando Díaz, Reset Type Studio and Pedro Arilla. See NOTICE for licences."
        )
        shell.show()
    except BaseException:
        shell.close()
        raise
    return shell


def _add_tabs(shell: Any, tool: Tool) -> None:
    """Keep both position editors alive and route the footer to the visible one."""
    from PythonQt import QtGui

    from .._kerning_ui import combo, get, row
    from ._shared import SHOWN_NAMES

    position = QtGui.QWidget()
    layout = QtGui.QVBoxLayout(position)
    mode = row(
        position,
        layout,
        "Position",
        combo(position, ["Copy offsets", "Set locations"]),
        "Copy component positions between masters, or change which variation of a base glyph a component uses.",
    )
    stack = QtGui.QStackedWidget(position)
    layout.addWidget(stack)
    for spec in tabs(APP):
        if spec.title in ("Offsets", "Locations"):
            panel = spec.build(shell)
            panel.layout().setContentsMargins(0, 0, 0, 0)
            stack.addWidget(panel)
            if spec.title == "Offsets":
                shell.add_tab(TabSpec("Position", lambda _: position))
        else:
            page = shell.add_tab(spec)
            if spec.title == "Build":
                recipes = page

    pages = {view.__self__.widget: view.__self__ for view in tool.views}
    build = pages[recipes]
    offsets = pages[stack.widget(0)]

    def refresh(*, opening: bool = False) -> None:
        tool.reload()
        if tool.package is None:
            return
        # Reuse the tabs’ selection instead of scanning the font again on open.
        if opening and any(len(panel.glyphs) > SHOWN_NAMES for panel in pages.values()):
            build.dump_status.setText(
                "Press Show selection to list all selected layers."
            )
            return
        build.dump()

    for panel in pages.values():
        panel.apply_button.hide()

    def activate(*args: Any) -> None:
        page = get(shell.tabs.currentWidget)
        stack.setCurrentIndex(get(mode.currentIndex))
        panel = pages.get(get(stack.currentWidget) if page == position else page)
        if panel is None:
            set_help(
                shell.apply_button,
                "Apply Changes",
                "Choose a task tab to change components.",
            )
            return
        if panel is offsets and offsets.defer_large:
            offsets.defer_large = False
            offsets.contain(offsets.replan)()
        shell.set_actions(
            page,
            refresh=refresh,
            apply=panel.apply,
            ready=panel.can_apply,
            apply_label=panel.ACTION,
        )
        set_help(shell.apply_button, panel.ACTION, panel.APPLY_HELP)

    set_help(
        shell.refresh_button,
        "Refresh",
        "Reads the selected glyphs again for all tabs. This clears recipe checks and "
        "discards location edits you have not applied.",
    )
    shell.connect(shell.tabs.currentChanged, activate)
    shell.connect(mode.currentIndexChanged, activate)
    activate()
    refresh(opening=True)


def glyph_preview(shell: Any, tool: Tool) -> Any:
    """A control-less TGlyph of the current font, or None without a font."""
    font = tool.font()
    if font is None:
        return None
    package = shell.package()
    layer = str(package.master) if package is not None else None
    return fontui.glyph_view(font, shell.widget, layer=layer, controls=False, label_prefix=APP,
                             hint_check=shell.hint_check)  # fmt: skip


__all__ = ["ATTRIBUTE", "glyph_preview", "show", "tool_for"]
