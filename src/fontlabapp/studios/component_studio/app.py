# this_file: src/fontlabapp/studios/component_studio/app.py
# SPDX-License-Identifier: Apache-2.0
"""Component Studio window assembly: shell, shared ``Tool`` state and the TGlyph preview."""

from typing import Any

import fontlabapp.fontui as fontui
from fontlabapp.qt.help import set_help
from fontlabapp.studios import tabs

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
    """One tab for each task; the action bar follows the visible one."""
    from .._kerning_ui import get
    from ._shared import SHOWN_NAMES
    from .build import BuildPanel
    from .offsets import OffsetsPanel

    for spec in tabs(APP):
        shell.add_tab(spec)
    pages = {view.__self__.widget: view.__self__ for view in tool.views}
    build = next(p for p in pages.values() if isinstance(p, BuildPanel))
    offsets = next(p for p in pages.values() if isinstance(p, OffsetsPanel))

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

    for widget, panel in pages.items():
        more = (
            (panel.show_button, panel.check_button) if panel is build else ()
        )
        shell.set_actions(
            widget,
            refresh=refresh,
            apply=panel.apply,
            ready=panel.can_apply,
            apply_label=panel.ACTION,
            replaces=panel.footer_twins,
            more=more,
        )

    def activate(*args: Any) -> None:
        panel = pages.get(get(shell.tabs.currentWidget))
        if panel is None:
            return
        if panel is offsets and offsets.defer_large:
            offsets.defer_large = False
            offsets.contain(offsets.replan)()
        set_help(shell.apply_button, panel.ACTION, panel.APPLY_HELP)

    set_help(
        shell.refresh_button,
        "Refresh",
        "Reads the selected glyphs again for all tabs. This clears recipe checks and "
        "discards location edits you have not applied.",
    )
    shell.connect(shell.tabs.currentChanged, activate)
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
