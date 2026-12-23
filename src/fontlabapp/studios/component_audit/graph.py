# this_file: src/fontlabapp/studios/component_audit/graph.py
# SPDX-License-Identifier: Apache-2.0
"""Launch the Scriptmix Component Graph from the Composites tab."""

from typing import Any

from .._kerning_ui import button
from ._shared import backends


def graph_button(panel: Any, buttons: Any) -> Any:
    """The graph reads the whole current master independently of the table."""

    def open_graph() -> None:
        panel.window = backends().graph.show()
        if panel.tool.package is None:
            panel.window.mode.setCurrentIndex(1)
            panel.say("Component graph example opened")
        else:
            panel.say("Component graph opened")

    return button(
        panel.widget,
        buttons,
        "Open graph",
        lambda: panel.run(open_graph),
        help="Opens a movable graph of the whole current master in a separate window. "
        "Arrows link composites to the glyphs they use. Moving glyphs in the graph leaves the font unchanged.",
    )
