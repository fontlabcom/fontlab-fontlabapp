# this_file: src/fontlabapp/studios/kerning_proof/app.py
# SPDX-License-Identifier: Apache-2.0
"""Captured-font AppShell assembly for the three Kerning Proof tasks."""

from typing import Any

import fontlabapp.fontui as fontui
from fontlabapp.core.scripting import current_package
from fontlabapp.qt.help import set_help
from fontlabapp.studios import TabSpec
from fontlabapp.studios._kerning import ERRORS, SHOWN_GLYPHS, Tool

from . import APP, TAB_TITLES


def metrics_preview(shell: Any, tool: Tool) -> Any:
    """Proof never enables TMetrics metric or kerning writes."""
    font = tool.font()
    if font is None:
        return None
    return fontui.metrics_preview(
        font, shell.widget, controls=False, read_only=True, hint_check=shell.hint_check
    )


def show(
    parent: Any = None, *, package: Any = None, font: Any = None, preview: Any = None
) -> Any:
    """Open a window bound to the package and Fontport font captured at launch."""
    from .pairs import PairsPanel
    from .tabs import SymmetryPanel, TextPanel

    source = package or current_package
    captured_package = source()
    captured_id = getattr(captured_package, "id", None)

    def target() -> Any:
        if getattr(source(), "id", None) != captured_id:
            raise ValueError(
                "The original font is no longer current; reopen this tool."
            )
        return captured_package

    captured_font = (font or fontui.current_font)()
    shell = fontui.app_shell(APP, "tmetrics", parent=parent, package=target)
    try:
        tool = Tool(shell, APP, font=lambda: captured_font)
        shell.kerning_proof = tool
        tool.reload()
        tool.preview = (preview or metrics_preview)(shell, tool)
        if tool.preview is not None:
            shell.set_preview(tool.preview)
            tool.preview.set_layer(tool.current)
        text = ""
        if tool.package is not None:
            try:
                text = "".join(
                    f"/{name}" for name in tool.selected_names()[:SHOWN_GLYPHS]
                )
            except ERRORS as error:
                tool.say(f"Could not read the selection. {error}")
        panels = dict(
            zip(
                TAB_TITLES,
                (PairsPanel(tool, text), TextPanel(tool, text), SymmetryPanel(tool)),
                strict=True,
            )
        )
        for title, panel in panels.items():
            shell.add_tab(TabSpec(title, lambda shell, panel=panel: panel.widget))
        shell.kerning_proof_tabs = panels
        set_help(
            shell.refresh_button,
            "Refresh",
            "Reads the pairs or outlines for the text in this tab again. "
            "On Symmetry it clears the report. Discard or apply any preview first.",
        )
        set_help(
            shell.preview_button,
            "Preview Changes",
            "Checks the ticked pairs. On Symmetry, compares kerning for pairs in both orders, such as AV and VA. "
            "Changing the text rebuilds the list with every pair ticked. The font stays unchanged.",
        )

        def apply_help(index: int) -> None:
            if shell.tabs.widget(index) == panels["Symmetry"].widget:
                set_help(
                    shell.apply_button,
                    "Apply Symmetry",
                    "Makes the listed pairs match in both directions in one Undo step. "
                    "A new value of zero removes both pairs. Class changes affect every member.",
                )
            else:
                set_help(
                    shell.apply_button,
                    "Apply Changes",
                    "Writes the ticked glyph pairs in the chosen masters in one Undo step. "
                    "Use Preview Changes on the Pairs tab first.",
                )

        shell.connect(shell.tabs.currentChanged, apply_help)
        apply_help(0)
        shell.set_about(
            "Source: https://github.com/fontlabcom/fontlab-fontlabapp\n"
            "Text tools: FontLab App contributors, Apache-2.0.\n"
            "Symmetry: independent implementation after Vassil Kateliev / Karandash Type Foundry, "
            "Science Gothic; original licence undeclared, no original body copied."
        )
        shell.show()
    except BaseException:
        shell.close()
        raise
    return shell
