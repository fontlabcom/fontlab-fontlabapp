# this_file: src/fontlabapp/studios/anchor_transfer/app.py
# SPDX-License-Identifier: Apache-2.0
"""Anchor Transfer window assembly: shell, shared ``Tool`` state and the TGlyph preview."""

from typing import Any

import fontlabapp.fontui as fontui
from fontlabapp.qt.help import set_help
from fontlabapp.studios import tabs

from .._kerning import Tool
from . import APP, register_tabs

ATTRIBUTE = "anchor_transfer_tool"
# Keep the registered titles stable for scripts that look up a tab.
TAB_LABELS = {
    "Between masters": "Masters",
    "Between fonts": "Fonts",
    "From components": "Components",
}


def tool_for(shell: Any) -> Tool:
    """The ``Tool`` of ``shell``, created on first use."""
    tool = getattr(shell, ATTRIBUTE, None)
    if tool is None:
        tool = Tool(shell, APP)
        setattr(shell, ATTRIBUTE, tool)
    return tool


def _bind_actions(shell: Any, tool: Tool) -> None:
    from .._kerning_ui import get

    panels = {view.__self__.widget: view.__self__ for view in tool.views}
    for panel in panels.values():
        shell.set_actions(
            panel.widget,
            refresh=tool.reload,
            apply=panel.apply,
            apply_label=panel.ACTION,
            ready=lambda p=panel: get(p.apply_button.isEnabled),
            replaces=[panel.apply_button],
        )

    def action_help(*args: Any) -> None:
        tab = panels.get(get(shell.tabs.currentWidget))
        if tab is None:
            set_help(
                shell.apply_button,
                "Apply Changes",
                "Choose a transfer tab to edit anchors.",
            )
        else:
            set_help(shell.apply_button, tab.ACTION, tab.APPLY_HELP)

    shell.connect(shell.tabs.currentChanged, action_help)
    action_help()


def show(
    parent: Any = None, *, package: Any = None, font: Any = None, preview: Any = None
) -> Any:
    """Open Anchor Transfer for the current font; return the shell.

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
        for index, spec in enumerate(tabs(APP)):
            shell.add_tab(spec)
            if spec.title in TAB_LABELS:
                shell.tabs.setTabText(index, TAB_LABELS[spec.title])
        shell.set_about(
            "FontLab App contributors · Apache-2.0. See NOTICE for component licences."
        )
        _bind_actions(shell, tool)
        tool.reload()
        shell.show()
    except BaseException:
        shell.close()
        raise
    return shell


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
