# this_file: src/fontlabapp/studios/shape_generators/app.py
# SPDX-License-Identifier: Apache-2.0 AND MIT
"""Five specialized generators in a captured-font AppShell."""

from typing import Any

import fontlabapp.fontui as fontui  # noqa: PLR0402 - avoid native parent fallback
from fontlabapp.core.scripting import current_package
from fontlabapp.studios import TabSpec
from fontlabapp.qt.help import set_help

from .._kerning import Tool
from .._kerning_ui import get
from ..derived_glyphs.outline import bind
from .angular import AngularPanel
from .medial import MedialPanel
from .panel import GeneratorPanel

APP = "Shape Generators"


def show(
    parent: Any = None,
    *,
    package: Any = None,
    font: Any = None,
    preview: Any = None,
    angular_backend: Any = None,
    preferences: Any = None,
) -> Any:
    """Open the original algorithms with explicit Preview/Apply and owned teardown."""
    getter = package or current_package
    captured = getter()
    captured_id = None if captured is None else captured.id

    def bound_package() -> Any:
        live = getter()
        if (None if live is None else live.id) != captured_id:
            raise ValueError("The font changed. Reopen Shape Generators.")
        return live

    shell = fontui.app_shell(APP, "tglyph", parent=parent, package=bound_package)
    try:
        tool = shell.shape_generators_tool = Tool(shell, APP, font=font)
        tool.reload()
        captured_font = tool.font()
        tool._font = lambda: captured_font
        tool.preview = (
            preview(shell, tool)
            if preview
            else (
                fontui.glyph_view(
                    captured_font,
                    shell.widget,
                    layer=tool.current,
                    controls=False,
                    label_prefix=APP,
                    hint_check=shell.hint_check,
                    read_only=True,
                )
                if captured_font is not None
                else None
            )
        )
        if tool.preview is not None:
            shell.set_preview(tool.preview)
        angular = AngularPanel.__new__(AngularPanel)
        try:
            AngularPanel.__init__(
                angular, tool, backend=angular_backend, preferences=preferences
            )
        except BaseException as error:
            fontui.cleanup_failed_window(angular, error)
            raise
        shell.add_tab(TabSpec("Angularizzle", lambda owner: angular))
        for mode, title in (
            ("comb", "Comb"),
            ("sandblast", "Sandblast"),
            ("sansomatic", "Sansomatic"),
        ):
            panel = GeneratorPanel(tool, mode)
            shell.add_tab(TabSpec(title, lambda owner, panel=panel: panel.widget))
            panel.reload_view()
        medial = MedialPanel(tool)
        bind(shell, tool, medial, "Medial ra")
        set_help(
            shell.refresh_button,
            "Refresh",
            "Checks the same glyphs again. On Angularizzle this shows the opening "
            "contour counts. To work on other glyphs, choose Use selection or reopen Angularizzle.",
        )

        actions = {
            "Medial ra": "Creates medial ra variants in every master. "
            "Each new glyph takes one Undo step, then all the outlines take one more.",
            "Angularizzle": "Replaces first-master outlines with straight segments and marks those layers in one Undo step. "
            "With exactly one selected occurrence, each pass starts from the original selected layer and you can Restore. "
            "Multiple occurrences, even of the same glyph, use first-master outlines and end the session.",
            "Comb": "Replaces the listed ribbons with strips in one Undo step. "
            "The strips have new nodes.",
            "Sandblast": "Cuts the listed holes in the selected glyphs in one Undo step. "
            "The holes are editable contours.",
            "Sansomatic": "Builds geometric capitals in empty layers and sets their advances "
            "in one Undo step. Supports A E F H I L N O S T V X Y Z. "
            "Existing drawings stay as they are.",
        }

        def apply_help(index: int) -> None:
            text = actions.get(shell.tabs.tabText(index))
            if text:
                set_help(shell.apply_button, get(shell.apply_button.text), text)

        shell.connect(shell.tabs.currentChanged, apply_help)
        apply_help(0)
        shell.set_about(
            "Angularizzle by Luke Prowse, NaN (Apache-2.0 and MIT). Other generators after Simon Cozens (MIT).\n"
            "https://github.com/simoncozens/GlyphsScripts\n"
            "FontLab App integration (Apache-2.0)."
        )
        shell.show()
    except BaseException as error:
        fontui.cleanup_failed_window(shell, error)
        raise
    return shell
