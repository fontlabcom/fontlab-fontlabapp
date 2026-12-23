# this_file: src/fontlabapp/studios/interpolation_doctor/app.py
# SPDX-License-Identifier: Apache-2.0
"""Interpolation Doctor window assembly: shell, shared ``Studio`` state and TGlyph preview."""

from typing import Any

import fontlabapp.fontui as fontui
from fontlabapp.studios import tabs

from . import APP
from .session import ERRORS, Doctor, OverlayCloser


def studio_for(shell: Any) -> Doctor:
    """The ``Studio`` state of ``shell``, created on first use."""
    studio = getattr(shell, "interpolation_doctor", None)
    if studio is None:
        studio = shell.interpolation_doctor = Doctor(shell)
    return studio


def show(
    parent: Any = None, *, package: Any = None, font: Any = None, preview: Any = None
) -> Any:
    """Open Interpolation Doctor for the current font; return the shell.

    ``package``/``font`` are getters and ``preview`` a factory ``(shell, studio)``
    (tests inject them); by default the live package, Fontport font and an
    embedded control-less TGlyph are used.
    """
    shell = fontui.app_shell(APP, "tglyph", parent=parent, package=package)
    try:
        studio = shell.interpolation_doctor = Doctor(shell, font=font)
        studio.preview = (preview or _glyph_preview)(shell, studio)
        if studio.preview is not None:
            shell.set_preview(studio.preview)
        for spec in tabs(APP):
            shell.add_tab(spec)
        shell.set_about(
            "Credits: FontLab App contributors.\n"
            "Licence: Apache-2.0; see the package NOTICE and source licences.\n"
            + studio.audit.ABOUT
        )
        shell.children.append(OverlayCloser(studio))  # clears the ghost on close
        studio.reload()
        _open_selection(studio)
        shell.show()
    except BaseException:
        shell.close()
        raise
    return shell


def _open_selection(studio: Doctor) -> None:
    """Start every tab with the glyphs selected in the Font window."""
    if not studio.master:
        return
    hint = "Select glyphs in the Font window, or type glyph names."
    try:
        names = studio.use_selection()
    except (*ERRORS, TimeoutError, AttributeError):
        names = []
        studio.selection_snapshot = None
        studio.set_glyphs([])
        hint = "Could not read the Font window selection. Type glyph names or try Use font selection again."
    for view in studio.views:
        tab = view.__self__
        if hasattr(tab, "set_selection"):
            tab.set_selection(names)
        else:
            tab.targets.load(names)
    if not all(view.__self__.targets.valid for view in studio.views):
        return
    if not names:
        studio.say(f"{APP}: {hint}")
        return
    try:
        studio.views[0].__self__.run_check(opening=True)
        studio.show_glyph(names[0])
    except ERRORS as error:
        studio.say(f"{APP}: Could not display the selection. {error}")


def _glyph_preview(shell: Any, studio: Doctor) -> Any:
    font = studio.font()
    if font is None:
        return None
    return fontui.glyph_view(font, shell.widget, layer=studio.current, controls=False,
                             label_prefix=APP, hint_check=shell.hint_check)  # fmt: skip


__all__ = ["show", "studio_for"]
