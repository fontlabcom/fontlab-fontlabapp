# this_file: src/fontlabapp/studios/_kerning_app.py
# SPDX-License-Identifier: Apache-2.0
"""Window assembly shared by Kerning Browser and Kerning Batch: one ``AppShell``, one ``Tool``, TMetrics on top.

What: ``show`` opens the shell (``fontui.app_shell(app, "tmetrics")``), keeps
one ``studios._kerning.Tool`` on it, embeds a control-less read-only TMetrics
preview of the current font, adds every registered tab, reads the package and
shows the current master in the preview; any failure closes the shell and
re-raises. Used by ``kerning_browser.app`` and ``kerning_batch.app``.
"""

from collections.abc import Callable, Sequence
from typing import Any

import fontlabapp.fontui as fontui
from fontlabapp.core.scripting import _native_id, current_package
from fontlabapp.qt.help import set_help
from fontlabapp.studios import TabSpec, tabs

from ._kerning import ERRORS, SHOWN_GLYPHS, Tool

ATTRIBUTE = "kerning_tool"
IN_CONTEXT = "Kerning Batch"  # the window that shows each pair between plain letters


def tool_for(shell: Any, app: str) -> Tool:
    """The ``Tool`` of ``shell``, created on first use."""
    tool = getattr(shell, ATTRIBUTE, None)
    if tool is None:
        tool = Tool(shell, app)
        setattr(shell, ATTRIBUTE, tool)
    return tool


def show(
    app: str,
    register_tabs: Callable[[], Any],
    *,
    parent: Any = None,
    package: Any = None,
    font: Any = None,
    preview: Any = None,
    title: str | None = None,
    tab_titles: tuple[str, ...] | None = None,
    specs: Sequence[TabSpec] | None = None,
) -> Any:
    """Open ``app`` for the current font; return the shell."""
    shell = fontui.app_shell(title or app, "tmetrics", parent=parent, package=package)
    try:
        getter = package or current_package
        bound = capture_source(getter, deferred=True)
        pending = object()
        captured_font = pending

        def frozen_font() -> Any:
            nonlocal captured_font
            if captured_font is pending:
                bound()
                candidate = (font or fontui.current_font)()
                bound()
                captured_font = candidate
            return captured_font

        shell._package = bound
        tool = Tool(shell, app, font=frozen_font)
        setattr(shell, ATTRIBUTE, tool)
        tool.preview_factory = lambda: (preview or metrics_preview)(shell, tool)
        if specs is None:
            register_tabs()
            specs = tabs(app)
        for spec in specs:
            if tab_titles is None or spec.title in tab_titles:
                shell.add_tab(spec)
        bind_actions(shell, tool)
        shell.set_about(
            f"{title or app}\n"
            "Source: https://github.com/fontlabcom/fontlab-fontlabapp\n"
            "Credits: FontLab App contributors; see package NOTICE and each tab source for licences."
        )
        tool.reload()
        if tool.current and tool.preview is not None:
            tool.preview.set_layer(tool.current)
        if app in ("Kerning Browser", "Kerning Batch"):
            from ._kerning_ui import activate, follow_apply_help

            tool.in_context = app == IN_CONTEXT  # only now: one preview for the start
            follow_apply_help(shell)
            details = (
                "Energy uses the current selection. Untick exceptions before refreshing their list."
                if app == "Kerning Browser"
                else "The selected glyphs stay the same."
            )
            set_help(
                shell.refresh_button,
                "Refresh",
                f"Reads kerning again and updates the tables. Your settings stay the same. {details}",
            )
            if not activate(shell) and tool.current and tool.preview is not None:
                try:
                    names = tool.selected_names()[:SHOWN_GLYPHS]
                    if names:
                        tool.preview.set_text("/" + "/".join(names))
                except ERRORS as error:
                    tool.say(f"Cannot preview the selected glyphs. {error}")
        shell.show()
    except BaseException:
        shell.close()
        raise
    return shell


def capture_source(
    getter: Callable[[], Any], *, deferred: bool = False
) -> Callable[[], Any]:
    """Bind one valid font; deferred startup failures leave a recoverable shell."""
    unbound = object()
    captured = unbound if deferred else getter()
    identity = None if deferred else _native_id(captured)

    def bound() -> Any:
        nonlocal captured, identity
        current = getter()
        candidate_id = _native_id(current)
        if captured is unbound:
            if current is not None:
                tuple(getattr(current, "masters", ()))
                str(getattr(current, "master", ""))
            captured, identity = current, candidate_id
        if candidate_id != identity:
            raise ValueError(
                "The original font is no longer current; reopen this tool."
            )
        if captured is not None and getattr(captured, "isNull", False):
            raise ValueError("The original font is closed; reopen this tool.")
        return captured

    return bound


def bind_actions(shell: Any, tool: Tool) -> None:
    """Route bottom actions to the existing tab controllers without duplicating writers."""
    for view in tool.views:
        panel = view.__self__
        if panel.widget in getattr(shell, "_actions", {}):
            continue
        from ._kerning_ui import reloader

        apply = getattr(panel, "apply", None)
        main = getattr(panel, "bar_buttons", ())
        more = (*getattr(panel, "extra_buttons", ()), *main)
        shell.set_actions(
            panel.widget,
            refresh=reloader(shell, tool),
            apply=apply,
            ready=getattr(panel, "ready", None),
            apply_label=getattr(panel, "ACTION", "Apply Changes"),
            replaces=getattr(panel, "footer_twins", ()),
            more=more,
            primary=main[-1] if main else getattr(panel, "primary", "apply"),
        )


def metrics_preview(shell: Any, tool: Tool) -> Any:
    """A control-less read-only TMetrics of the current font, or None without a font."""
    font = tool.font()
    if font is None:
        return None
    view = fontui.metrics_preview(
        font, shell.widget, controls=False, hint_check=shell.hint_check, read_only=True
    )
    if getattr(tool, "app", "") == IN_CONTEXT:
        view.set_style(kerning=True, mode="text")
    return view


__all__ = ["ATTRIBUTE", "IN_CONTEXT", "metrics_preview", "show", "tool_for"]
