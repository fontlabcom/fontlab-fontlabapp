# this_file: src/fontlabapp/studios/derived_glyphs/app.py
# SPDX-License-Identifier: Apache-2.0
"""Derived Glyphs window assembly: shell, shared ``Tool`` state and the read-only TMetrics preview."""

from typing import Any

import fontlabapp.fontui as fontui
from fontlabapp.qt.help import set_help
from fontlabapp.studios import TabSpec, tabs

from .._kerning import ERRORS, Tool
from .._kerning_ui import TaskPage, get
from . import APP, register_tabs
from ._shared import bar_text

ATTRIBUTE = "derived_glyphs_tool"
CREDITS = (
    "FontLab samples by Adam Twardoch (Apache-2.0).\n"
    "Unicase after Pedro Arilla and Georg Seifert.\n"
    "https://github.com/fontlabcom/fontlab-python-scriptmix"
)


def add_tasks(shell: Any, title: str, tasks: dict[str, Any], actions: Any) -> None:
    """Keep each task's controls and preview when switching a shared tab.

    A task reads the font and binds its actions on its first visit only.
    """
    panels = list(tasks.values())
    derived = panels[0].tool.app == APP
    bindings = {}
    page = panels[0].widget

    def current() -> bool:
        return not derived or get(shell.tabs.currentWidget) == page

    def bind_task(index: int) -> None:
        if not current():
            return
        panel = panels[index]
        if index not in bindings:
            shell.set_actions(page)  # A failed first visit must never leave the previous writer active.
            bindings[index] = actions(panel)
        shell.set_actions(panel.widget, apply_label=panel.ACTION, **bindings[index])
        for added in bindings[index].get("more", ()):
            # Added after the window was polished, so it takes the bar's text size.
            added.setFont(get(shell.refresh_button.font))
        shell._actions[page] = shell._actions[panel.widget]
        shell._tab_changed()
        if derived:
            set_help(shell.apply_button, panel.ACTION, panel.APPLY_HELP)
        if panel.status.text():
            # Stored for the tab, so it shows also when the user opens it later.
            shell.set_status(bar_text(panel.status.text()), page)

    tasks_page = None
    if len(panels) > 1:
        tasks_page = _Tasks(
            shell,
            {name: panel.widget for name, panel in tasks.items()},
            "Choose which copies to create from the selected glyphs. Each task keeps its own settings."
            if title == "Copies"
            else "Add a shadow or replace the drawings with hollow outlines. Each effect keeps its own settings.",
            bind_task,
        )
        page = tasks_page.widget

    shell.add_tab(TabSpec(title, lambda owner: page))

    def activate(*_: Any) -> None:
        if current():
            bind_task(get(tasks_page.stack.currentIndex) if tasks_page else 0)

    if derived:
        shell.connect(shell.tabs.currentChanged, activate)
    activate()


class _Tasks(TaskPage):
    """``TaskPage`` that binds a task when the user first opens it."""

    def __init__(self, shell: Any, pages: dict, help: str, bind_task: Any) -> None:
        self.bind_task = bind_task  # the base class chooses the first task
        super().__init__(shell, "Task", pages, help)
        for box in self.selectors:
            box.setObjectName("Task")

    def choose(self, index: int) -> None:
        for box in self.selectors:
            blocked = box.blockSignals(True)
            box.setCurrentIndex(index)
            box.blockSignals(blocked)
        self.stack.setCurrentIndex(index)
        self.areas = self.owners[index].areas
        self.bind_task(index)  # also sets the F1 text of Apply
        self.shell._tab_changed()


def _direct_actions(panel: Any) -> dict:
    """The text-preview window keeps the original panels' Apply checks."""
    panel.reload_view()
    own = tuple(
        getattr(panel, name)
        for name in ("preview_button", "check_button")
        if hasattr(panel, name)
    )
    return dict(
        apply=lambda: panel.run(panel.apply),
        ready=panel.apply_button.isEnabled,
        more=own,
    )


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
    """Open Derived Glyphs for the current font; return the shell.

    ``package``/``font`` are getters and ``preview`` a factory ``(shell, tool)``
    (tests inject them); by default the live package, Fontport font and an
    embedded control-less, read-only TMetrics are used.
    """
    shell = fontui.app_shell(APP, "tmetrics", parent=parent, package=package)
    try:
        tool = Tool(shell, APP, font=font)
        setattr(shell, ATTRIBUTE, tool)
        tool.preview = (preview or metrics_preview)(shell, tool)
        if tool.preview is not None:
            shell.set_preview(tool.preview)
        tool.reload()
        register_tabs()
        built = {spec.title: spec.build(shell) for spec in tabs(APP)}
        panels = {view.__self__.widget: view.__self__ for view in tool.views}
        copies = {
            title: panels[built.pop(title)]
            for title in ("Small caps", "Sups & subs", "Tabular figures")
        }
        add_tasks(shell, "Copies", copies, _direct_actions)
        for title, widget in built.items():
            if widget in panels:
                add_tasks(shell, title, {title: panels[widget]}, _direct_actions)
            else:
                shell.add_tab(TabSpec(title, lambda owner, widget=widget: widget))
        shell.set_about(CREDITS)
        if tool.current and tool.preview is not None:
            tool.preview.set_layer(tool.current)
            try:
                names = tool.selected_names()[:60]
            except ERRORS as error:
                tool.say(str(error))
            else:
                if names:
                    tool.preview.set_text("/" + "/".join(names))
        shell.show()
    except BaseException:
        shell.close()
        raise
    return shell


def metrics_preview(shell: Any, tool: Tool) -> Any:
    """A control-less read-only TMetrics of the current font, or None without a font."""
    font = tool.font()
    if font is None:
        return None
    return fontui.metrics_preview(font, shell.widget, controls=False, label_prefix=APP,
                                  hint_check=shell.hint_check, read_only=True)  # fmt: skip


__all__ = ["ATTRIBUTE", "metrics_preview", "show", "tool_for"]
