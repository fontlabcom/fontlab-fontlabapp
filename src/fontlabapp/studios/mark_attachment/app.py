# this_file: src/fontlabapp/studios/mark_attachment/app.py
# SPDX-License-Identifier: Apache-2.0
"""Mark Attachment window assembly: shell, shared ``Tool`` state and the read-only TMetrics preview."""

from typing import Any

from fontlabapp.qt.help import set_help

from .. import _kerning_app
from .._kerning_ui import get
from . import APP, register_tabs


def tool_for(shell: Any) -> Any:
    """The ``Tool`` of ``shell``, created on first use."""
    return _kerning_app.tool_for(shell, APP)


def show(
    parent: Any = None, *, package: Any = None, font: Any = None, preview: Any = None
) -> Any:
    """Open Mark Attachment for the current font; return the shell.

    ``package``/``font`` are getters and ``preview`` a factory ``(shell, tool)``
    (tests inject them); by default the live package, Fontport font and an
    embedded control-less read-only TMetrics are used.
    """
    shell = _kerning_app.show(
        APP, register_tabs, parent=parent, package=package, font=font, preview=preview
    )
    shell.set_about(
        "Mark Attachment · FontLab App contributors\n"
        "Apache-2.0. See the package NOTICE and source files for individual licences."
    )
    panels = {view.__self__.widget: view.__self__ for view in shell.kerning_tool.views}

    for widget, panel in panels.items():
        if hasattr(panel, "sample_button"):  # Save sample belongs to the bar
            shell.set_actions(
                widget,
                refresh=shell.kerning_tool.reload,
                apply=panel.apply,
                ready=panel.ready,
                apply_label=panel.ACTION,
                replaces=panel.footer_twins,
                more=(panel.sample_button,),
            )
            # The window is shown: the bar does not give a late button its font.
            panel.sample_button.setFont(get(shell.refresh_button.font))
        elif not hasattr(panel, "apply"):  # a read-only tab
            shell.set_actions(
                widget, refresh=shell.kerning_tool.reload, primary="refresh"
            )

    def action_help(index: int) -> None:
        panel = panels.get(shell.tabs.widget(index))
        if hasattr(panel, "APPLY_HELP"):
            set_help(shell.apply_button, panel.ACTION, panel.APPLY_HELP)
        else:
            set_help(
                shell.apply_button,
                "Apply Changes",
                "Choose Align by anchor or Cursive to edit selected glyphs.",
            )

    shell.connect(shell.tabs.currentChanged, action_help)
    action_help(0)
    return shell


__all__ = ["show", "tool_for"]
