# this_file: src/fontlabapp/studios/layer_manager/_modes.py
# SPDX-License-Identifier: Apache-2.0
"""A tab that holds several absorbed scripts, one per mode.

What: ``ModesPanel`` shows a "Mode" choice and the panel of the chosen
mode below it; the other modes' panels stay built but hidden. Every mode
panel keeps its own controls, dry-run table, status and verb button, and
refreshes with the tab (the mode panels are not separate tab views).
Used by the Copy, Backups, Clean-up and Deliver tabs.
"""

from typing import Any

from .._kerning import Tool
from .._kerning_ui import TaskPage, get


class ModesPanel:
    """One tab for related tasks; subclasses set ``MODES``: ``((mode title, panel class), ...)``.

    A combo at the top of each task's settings switches. Every task keeps its
    own areas, results and action bar buttons (see ``TaskPage``).
    """

    MODES: tuple[tuple[str, type], ...] = ()

    def __init__(self, tool: Tool) -> None:
        self.tool = tool
        self.panels = []
        for _, kind in self.MODES:
            panel = kind(tool)
            tool.views.remove(panel.reload_view)
            self.panels.append(panel)
        self.page = TaskPage(
            tool.shell,
            "Mode",
            {title: panel.widget for (title, _), panel in zip(self.MODES, self.panels)},
            "Chooses the layer task shown in this tab. Each task keeps its own controls and results.",
        )
        self.widget = self.page.widget
        self.mode = self.page.selectors[0]
        for box in self.page.selectors:
            box.currentIndexChanged.connect(lambda *args: self.switch())
        tool.views.append(self.reload_view)

    def current(self) -> Any:
        return self.panels[max(get(self.page.stack.currentIndex), 0)]

    def switch(self) -> None:
        """Say the result of the task that the user chose."""
        show = getattr(self.current(), "show_status", None)
        if show is not None:
            show()

    def reload_view(self) -> None:
        for panel in self.panels:
            panel.reload_view()


__all__ = ["ModesPanel"]
