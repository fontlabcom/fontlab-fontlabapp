# this_file: src/fontlabapp/fontui/snapshot_audit.py
# SPDX-License-Identifier: Apache-2.0
"""Shared shell windows of read-only report tabs over the existing snapshot owners.

What: each route reuses an existing ``(capture, render, status)`` triple (the one
its own dialog already uses) in one tab of the shared ``AppShell``. Refresh
replaces the whole report atomically; a failed capture clears the text and
shows the reason in the shell status. Reports never write fonts or files.
Close: a completed shell close releases the module handle.
"""

from collections.abc import Callable
from threading import current_thread, main_thread
from typing import Any

from PythonQt import QtCore, QtGui

from fontlabapp.qt.help import set_help
from fontlabapp.qt.properties import value

from .appshell import AppShell
from .fly_page import FlyPage

_HANDLES: list[Any] = []


class SnapshotAuditTab(FlyPage):
    """One report tab: selectable read-only text and an atomic Refresh.

    ``description`` is the F1 help of the report and the hint of an empty one.
    """

    on_demand = False
    window_big: bool | None = None  # True: a long report opens in a big window
    by_title: dict[str, type] = {}
    output_type = QtGui.QPlainTextEdit
    refresh_help = "Reads the fonts again and replaces only the report on this tab."

    def __init__(
        self,
        shell: Any,
        title: str,
        description: str,
        capture: Callable[[], Any],
        render: Callable[[Any], str],
        status: Callable[[Any], str],
    ) -> None:
        super().__init__(shell.widget)
        self.shell, self.title = shell, title
        self._capture, self._render, self._status = capture, render, status
        self.report = None
        self.message = ""
        self.output = self.output_type()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText(description)
        set_help(self.output, title, description)
        self.process.addWidget(self.output, 1)
        shell.set_actions(self, refresh=self.refresh, primary="refresh")

    def set_message(self, message: str) -> None:
        """Keep the result or refusal visible on return to this tab."""
        self.message = message
        self.shell.set_status(message, self)

    def _display(self, report: Any, text: str) -> None:
        """Finish drawing before publishing the report for selection."""
        self.output.setPlainText(text)

    def refresh(self) -> None:
        """Replace the whole snapshot, or clear it and show the read failure."""
        self.report = None
        try:
            report = self._capture()
            text, status = self._render(report), self._status(report)
            self._display(report, text)
        except Exception as error:  # noqa: BLE001 - contain capture and display failures
            self.output.clear()
            self.set_message(str(error))
            return
        self.report = report
        self.set_message(status)


class _Spec:
    def __init__(
        self, title: str, *parts: Any, tab_type: type = SnapshotAuditTab
    ) -> None:
        self.title, self.parts, self.tab_type = title, parts, tab_type

    def build(self, shell: Any) -> Any:
        tab = self.tab_type(shell, self.title, *self.parts)
        shell.snapshot_tabs = [*getattr(shell, "snapshot_tabs", ()), tab]
        return tab


class SnapshotShell(AppShell):
    """The shell; a completed close releases the module handle."""

    def show_status(self, index: int) -> None:
        """Show the active report's own result, including any selection hint."""
        self.set_status(
            self.snapshot_tabs[index].message
            if 0 <= index < len(self.snapshot_tabs)
            else ""
        )

    def close(self) -> None:
        super().close()
        if self in _HANDLES:
            _HANDLES.remove(self)


def show_snapshots(
    title: str,
    routes: tuple,
    about: str,
    *,
    parent: Any = None,
    only: str | None = None,
    tab_type: type = SnapshotAuditTab,
) -> Any:
    """Open one shell with a tab per route ``(title, description, capture, render, status)``.

    ``only`` selects a single route by title; ``tab_type`` replaces the tab class. Native captures run on the main thread.
    """
    if current_thread() is not main_thread():
        raise RuntimeError("Open report windows on the main UI thread.")
    chosen = [r for r in routes if only is None or r[0] == only]
    if not chosen:
        raise ValueError(f"Unknown report: {only}")
    shell = SnapshotShell(title, None, parent=parent)
    shell.big = tab_type.window_big
    _HANDLES.append(shell)
    try:
        for route in chosen:
            cls = tab_type.by_title.get(route[0], tab_type)
            shell.add_tab(_Spec(*route, tab_type=cls))
        shell.set_about(about)
        shell.status.setTextFormat(QtCore.Qt.PlainText)
        for tab in shell.snapshot_tabs:
            if tab_type.on_demand and only is None:
                tab.message = "Press Refresh to run this report."
            else:
                tab.refresh()
        shell.connect(shell.tabs.currentChanged, shell.show_status)
        shell.show_status(value(shell.tabs, "currentIndex"))
        set_help(
            shell.close_button,
            "Close",
            "Closes the reports and leaves your fonts open.",
        )
        set_help(shell.refresh_button, "Refresh", tab_type.refresh_help)
        shell.show()
    except BaseException as error:
        try:
            shell.close()
        except Exception as cleanup:  # noqa: BLE001 - retain the failed owner visibly
            error.add_note(f"{title} cleanup incomplete; owner retained: {cleanup}")
        raise
    return shell
