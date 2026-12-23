# this_file: src/fontlabapp/studios/vertical_metrics/app.py
# SPDX-License-Identifier: Apache-2.0
"""Vertical Metrics & Zones window assembly: shell, shared ``Tool`` state and the read-only TMetrics preview."""

from typing import Any

from .. import _kerning_app
from .._kerning import ERRORS
from . import APP, register_tabs

SHOWN_GLYPHS = 60  # Same preview limit as Advance Widths.


def tool_for(shell: Any) -> Any:
    """The ``Tool`` of ``shell``, created on first use."""
    return _kerning_app.tool_for(shell, APP)


def show(
    parent: Any = None, *, package: Any = None, font: Any = None, preview: Any = None
) -> Any:
    """Open Vertical Metrics & Zones for the current font; return the shell.

    ``package``/``font`` are getters and ``preview`` a factory ``(shell, tool)``
    (tests inject them); by default the live package, Fontport font and an
    embedded control-less read-only TMetrics are used.
    """
    return configure(
        _kerning_app.show(
            APP,
            register_tabs,
            parent=parent,
            package=package,
            font=font,
            preview=preview,
            title="Vertical Metrics",
        )
    )


def show_font_metrics(
    parent: Any = None, *, package: Any = None, font: Any = None, preview: Any = None
) -> Any:
    """Open the Font Info metrics table and whole-font calculation routes."""
    return configure(
        _kerning_app.show(
            APP,
            register_tabs,
            parent=parent,
            package=package,
            font=font,
            preview=preview,
            title="Font Metrics",
            tab_titles=("Metrics table", "Calculate"),
        )
    )


show_vertical_metrics = show


def configure(shell: Any) -> Any:
    """Start the text preview with the Font window selection."""
    shell.set_about(
        "FontLab App contributors · Apache-2.0\n"
        "See the package NOTICE for component credits and licences."
    )
    tool = shell.kerning_tool
    if tool.preview is not None and tool.package is not None:
        try:
            names = tool.selected_names()[:SHOWN_GLYPHS]
            if names:
                tool.preview.set_text("/" + "/".join(names))
        except ERRORS as error:
            tool.say(f"Could not preview the selection. {error}")
    return shell


__all__ = ["show", "show_font_metrics", "show_vertical_metrics", "tool_for"]
