# this_file: src/fontlabapp/studios/kerning_batch/app.py
# SPDX-License-Identifier: Apache-2.0
"""Kerning Batch window assembly: shell, shared ``Tool`` state and the read-only TMetrics preview."""

from typing import Any

from fontlabapp.qt.help import set_help

from .. import TabSpec, _kerning_app, tabs
from . import APP, register_tabs


def tool_for(shell: Any) -> Any:
    """The ``Tool`` of ``shell``, created on first use."""
    return _kerning_app.tool_for(shell, APP)


def show(
    parent: Any = None,
    *,
    package: Any = None,
    font: Any = None,
    preview: Any = None,
    consolidated: bool = False,
) -> Any:
    """Open Kerning Batch for the current font; return the shell.

    ``package``/``font`` are getters and ``preview`` a factory ``(shell, tool)``
    (tests inject them); by default the live package, Fontport font and an
    embedded control-less read-only TMetrics are used.
    """
    from . import TAB_TITLES
    from .._kerning_ui import task_page

    register_tabs()
    specs = {spec.title: spec for spec in tabs(APP)}
    if not consolidated:
        values = (specs["Round"], specs.pop("Scale"))

        def build_values(shell: Any) -> Any:
            pages = {spec.title: spec.build(shell) for spec in values}
            _kerning_app.bind_actions(shell, tool_for(shell))
            return task_page(
                shell,
                "Action",
                pages,
                "Round kerning to a multiple of a step or scale it by a percentage. "
                "Each action keeps its own master and zero settings.",
            )

        specs["Round"] = TabSpec("Round & scale", build_values)

    shell = _kerning_app.show(
        APP,
        register_tabs,
        parent=parent,
        package=package,
        font=font,
        preview=preview,
        tab_titles=TAB_TITLES[:-1] if consolidated else None,
        specs=tuple(specs.values()),
    )
    set_help(
        shell.refresh_button,
        "Refresh",
        "Reads kerning from the font again and updates the tables. "
        "Your settings and the choice of glyphs stay the same.",
    )
    shell.set_about(
        "Source: https://github.com/fontlabcom/fontlab-fontlabapp\n"
        "FontLab App contributors (Apache-2.0). Science Gothic Cutoff by "
        "Vassil Kateliev / Karandash Type Foundry, source licence undeclared, no original body copied.\n"
        "https://github.com/googlefonts/science-gothic"
        + (
            ""
            if consolidated
            else "\nPunctuation after Simon Cozens (MIT). https://github.com/simoncozens/GlyphsScripts"
        )
    )
    return shell


__all__ = ["show", "tool_for"]
