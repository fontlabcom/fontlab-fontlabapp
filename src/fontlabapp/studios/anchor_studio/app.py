# this_file: src/fontlabapp/studios/anchor_studio/app.py
# SPDX-License-Identifier: Apache-2.0
"""Anchor Studio window assembly: shell, shared ``Studio`` state and TGlyph preview."""

from typing import Any

import fontlabapp.fontui as fontui
from fontlabapp.studios import tabs

from .._kerning import ERRORS
from . import APP
from .session import Studio


def studio_for(shell: Any) -> Studio:
    """The ``Studio`` state of ``shell``, created on first use."""
    studio = getattr(shell, "anchor_studio", None)
    if studio is None:
        studio = shell.anchor_studio = Studio(shell)
    return studio


def show(parent: Any = None, *, package: Any = None, font: Any = None, preview: Any = None) -> Any:
    """Open Anchor Studio for the current font; return the shell.

    ``package``/``font`` are getters and ``preview`` a factory ``(shell, studio)``
    (tests inject them); by default the live package, Fontport font and an
    embedded control-less TGlyph are used.
    """
    shell = fontui.app_shell(APP, "tglyph", parent=parent, package=package)
    try:
        studio = shell.anchor_studio = Studio(shell, font=font)
        studio.preview = (preview or _glyph_preview)(shell, studio)
        if studio.preview is not None:
            shell.set_preview(studio.preview)
        for spec in tabs(APP):
            shell.add_tab(spec)
        _follow_help(shell, studio)
        shell.set_about(
            "Anchor Studio — FontLab App contributors. Apache-2.0.\n"
            "Optical centre based on Simon Cozens’ GlyphsScripts (MIT, 2017).\n"
            "See the package NOTICE for component licences."
        )
        studio.reload()
        try:
            if studio.master:
                _open_selection(studio)
        except ERRORS as error:
            studio.say(f"Could not show the selection. {error}")
        shell.show()
    except BaseException:
        shell.close()
        raise
    return shell


def _open_selection(studio: Studio) -> None:
    """Read the selection once for all tabs, without running any editing action."""
    names = studio.use_selection()
    if not names:
        studio.say("Select glyphs in the Font window or type their names.")
        return
    from .tabs import LISTED_GLYPHS

    panels = [view.__self__ for view in studio.views]
    for panel in panels:
        panel.targets.load(names)
        before = studio.status
        panel.settle()
        if studio.status != before:  # a tab's own count belongs to that tab
            studio.shell.set_status(studio.status, panel.widget)
            studio.say(before)
    if not all(panel.targets.valid for panel in panels):
        return
    studio.show_glyph(names[0])
    anchors = studio.anchor_rows(names[:LISTED_GLYPHS])
    for panel in panels:
        panel.show_current(anchors)
    if len(names) > LISTED_GLYPHS:
        studio.say(f"Showing the first {LISTED_GLYPHS} glyphs. Actions use all {len(names)}.")
    elif not any(master == studio.master for _, master, *_ in anchors):
        studio.say("The selected glyphs have no anchors in this master.")


def _follow_help(shell: Any, studio: Studio) -> None:
    """The shared Preview and Apply buttons explain the operation of the shown tab."""
    panels = [view.__self__ for view in studio.views]

    def changed(*args: Any) -> None:
        for panel in panels:
            if panel.operations:
                panel.action_help()

    shell.connect(shell.tabs.currentChanged, changed)
    changed()


def _glyph_preview(shell: Any, studio: Studio) -> Any:
    font = studio.font()
    if font is None:
        return None
    return fontui.glyph_view(font, shell.widget, layer=studio.current, controls=False,
                             label_prefix=APP, hint_check=shell.hint_check)  # fmt: skip


__all__ = ["show", "studio_for"]
