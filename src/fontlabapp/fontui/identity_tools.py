# this_file: src/fontlabapp/fontui/identity_tools.py
# SPDX-License-Identifier: Apache-2.0
"""Embed retained task panels in AppShell with explicit preview acceptance."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from itertools import zip_longest
from typing import Any

from PythonQt import QtCore, QtGui

import fontlabapp.fontui as fontui
from fontlabapp.fontui.dialog_page import VIEW_ONLY
from fontlabapp.fontui.lifecycle import Owned
from fontlabapp.qt.help import set_help
from fontlabapp.qt.polish import polish
from fontlabapp.qt.properties import value
from fontlabapp.studios import TabSpec


@dataclass(frozen=True)
class Route:
    """A retained panel and its explicitly named task actions."""

    title: str
    build: Callable[[Any], Any]
    refresh: str | None = "reload"
    preview: str | None = "refresh"
    apply: str | None = None
    apply_label: str = "Apply Changes"
    buttons: tuple[str, ...] = ()
    more: tuple[str, ...] = ()  # buttons of the panel that belong in the action bar
    glyph_column: int | None = None
    glyph_table: str = "table"
    primary: str = ""  # the blue button: "refresh" or a panel attribute of ``more``
    preview_target: Callable[[Any], tuple[str, str | None]] | None = None
    preview_text: Callable[[Any], str] | None = None
    preview_signals: tuple[tuple[str, str], ...] = ()
    short_title: str = ""
    refresh_help: str = ""
    preview_help: str = ""
    apply_help: str = ""
    invalidate_on: Callable[[Any], Any] | None = None

    @property
    def shows_glyphs(self) -> bool:
        """False when the task has nothing for the preview; its table then gets the space."""
        return (
            self.glyph_column is not None
            or self.preview_target is not None
            or self.preview_text is not None
        )


def fingerprint(widget: Any) -> tuple:
    """Capture editable fields without interpreting or normalising source text."""
    return tuple(_states(widget))


def _states(widget: Any) -> Iterator[tuple]:
    """The parts of ``fingerprint``, one by one, so that a check can stop at a change."""
    fields = (
        (QtGui.QLineEdit, "text"),
        (QtGui.QPlainTextEdit, "toPlainText"),
        (QtGui.QTextEdit, "toPlainText"),
        (QtGui.QComboBox, "currentText"),
        (QtGui.QAbstractButton, "isChecked"),
        (QtGui.QSpinBox, "value"),
        (QtGui.QDoubleSpinBox, "value"),
    )
    # Key by kind and position, not id(): PythonQt (and PySide) recreate the
    # wrapper of a Qt-owned child such as QTableCornerButton after it is
    # garbage-collected, so its id() changes between Preview and Apply.
    for kind, attribute in fields:
        for index, child in enumerate(widget.findChildren(kind)):
            if not getattr(child, "isReadOnly", lambda: False)():
                yield kind.__name__, index, value(child, attribute)
    for view in widget.findChildren(QtGui.QAbstractItemView):
        yield view_state(view)


def unchanged(accepted: tuple, widget: Any) -> bool:
    """``accepted == fingerprint(widget)``, but it stops at the first difference."""
    end = object()
    return all(
        old == new for old, new in zip_longest(accepted, _states(widget), fillvalue=end)
    )


def view_state(view: Any) -> tuple:
    """Include editable/checkable cells and selection in accepted table/tree plans.

    The selection of a ``DialogPage.view_only`` view only chooses what the preview shows.
    """
    model = view.model()
    if model is None:
        return ()
    # A header is an item view too, and it shares the selection of its table.
    owner = view.parent() if view.inherits("QHeaderView") else view
    view_only = bool(owner.property(VIEW_ONLY))

    # Qt makes columnCount private on list models, which have one column.
    single_column = model.inherits("QAbstractListModel")

    def rows(parent: Any) -> tuple:
        result = []
        for row in range(model.rowCount(parent)):
            columns = 1 if single_column else model.columnCount(parent)
            cells = [model.index(row, column, parent) for column in range(columns)]
            result.append(
                tuple(
                    (
                        model.data(cell, QtCore.Qt.DisplayRole),
                        model.data(cell, QtCore.Qt.CheckStateRole),
                        not view_only and view.selectionModel().isSelected(cell),
                    )
                    for cell in cells
                )
            )
            result.append(rows(cells[0]))
        return tuple(result)

    return rows(QtCore.QModelIndex())


def clear_warning(shell: Any) -> None:
    """A pending refresh confirmation belongs only to the current tab and action."""
    if not value(shell.discard_button, "isHidden"):
        shell.discard_button.hide()
        shell.status.clear()


class EscapeGuard(QtGui.QWidget):
    """Embedded dialogs close through their shell, including keyboard dismissal."""

    def __init__(self, panel: Any, shell: Any):
        super().__init__(panel)
        self.shell = shell
        self.hide()
        panel.installEventFilter(self)

    def eventFilter(self, watched: Any, event: Any) -> bool:
        if (
            event.type() == QtCore.QEvent.KeyPress
            and event.key() == QtCore.Qt.Key_Escape
        ):
            self.shell._run_action("close")
            return True
        return False


class Panel(Owned):
    """Retain the panel's own cleanup and require a preview of unchanged inputs."""

    def __init__(self, shell: Any, route: Route):
        super().__init__(shell.tabs)
        self.shell, self.route = shell, route
        self.panel = None
        self.page = None
        try:
            self.panel = route.build(self.widget)
            page = getattr(self.panel, "page", None)
            self.page = page if hasattr(page, "areas") else None  # the fly shows its areas
            widget = self.panel.widget if isinstance(self.panel, Owned) else self.panel
            widget.setParent(self.widget)
            widget.setWindowFlags(QtCore.Qt.Widget)
            widget.setMinimumSize(0, 0)
            if isinstance(widget, QtGui.QDialog):
                # Hide the standalone heading before the shell sets its title.
                polish(widget)
                if widget.layout() is not None:
                    widget.layout().setContentsMargins(0, 0, 0, 0)
            self.layout.addWidget(widget)
            self.content = widget
            self.escape_guard = EscapeGuard(widget, shell)
            if isinstance(widget, QtGui.QDialog):
                self.connect(widget.finished, lambda *args: self.dismissed())
            names = ("close_button", "reload_button", "refresh_button")
            if route.apply:
                names += ("apply_button",)
            twins = [
                button
                for name in dict.fromkeys(names + route.buttons)
                if (button := getattr(self.panel, name, None)) is not None
            ]
            self.accepted = None
            current = shell.package()
            self.package_id = getattr(current, "id", None)
            table = getattr(self.panel, route.glyph_table, None)
            if (
                route.glyph_column is not None
                and table is not None
                and shell.preview is not None
            ):
                signal = (
                    table.activated
                    if isinstance(table, QtGui.QTreeView)
                    else table.itemActivated
                )
                self.connect(signal, self.activate)
                if isinstance(table, QtGui.QTreeView):
                    self.connect(table.clicked, self.activate)
                else:
                    self.connect(
                        table.itemSelectionChanged, lambda *args: self.selection()
                    )
            for attribute, signal in route.preview_signals:
                self.connect(
                    getattr(getattr(self.panel, attribute), signal),
                    lambda *args: self.sync_preview(),
                )
            if route.invalidate_on:
                self.connect(route.invalidate_on(self.panel), self.invalidate)
            if self.page is not None:
                self.page.on_glyph = self.load_glyph
                self.page.status.on_text = self.say
            primary = {}
            if route.primary:
                primary["primary"] = (
                    route.primary
                    if route.primary == "refresh"
                    else getattr(self.panel, route.primary)
                )
            shell.set_actions(
                self,
                **primary,
                refresh=self.refresh if route.refresh else None,
                preview=self.preview if route.preview else None,
                apply=self.apply if route.apply else None,
                replaces=twins,
                ready=self.ready,
                apply_label=route.apply_label,
                more=[getattr(self.panel, name) for name in route.more],
            )
            self.baseline = fingerprint(widget)  # after the bar took its buttons
        except BaseException:
            self.close()
            raise

    def is_current(self) -> bool:
        return self.shell.tabs.currentWidget() is self.widget

    def say(self, text: str) -> None:
        """Show the status text of the task in the action bar while its tab is open."""
        if self.is_current():
            self.shell.discard_button.hide()  # this text replaces its question
            self.shell.set_status(text)

    def show_status(self) -> None:
        """The status text of the tab that the user opened."""
        from fontlabapp.fontui.fly import READY_TEXT

        if self.page is not None:
            self.shell.set_status(str(value(self.page.status, "text")) or READY_TEXT)

    def refresh(self) -> None:
        """Ask before reloading a tab that may discard edits."""
        if self.route.apply and fingerprint(self.content) != self.baseline:
            self.shell.discard_button.show()
            self.shell.set_status(
                "Refreshing may discard edits. Choose Continue to refresh this tab."
            )
            return
        self.reload()

    def footer_help(self) -> None:
        for name in ("refresh", "preview", "apply"):
            button = getattr(self.shell, name + "_button")
            text = getattr(self.route, name + "_help")
            if text:
                set_help(button, value(button, "text"), text)
            elif not getattr(self.route, name):
                set_help(
                    button,
                    value(button, "text"),
                    "This action is unavailable on this tab.",
                )

    def discard(self) -> None:
        try:
            self.reload()
            self.shell._update_actions()
        except Exception as error:  # noqa: BLE001 - native button boundary
            self.shell.set_status(f"Refresh: {error}")

    def dismissed(self) -> None:
        if not self.shell.closed:
            self.shell._run_action("close")

    def selection(self) -> bool:
        table = getattr(self.panel, self.route.glyph_table, None)
        if table is None:
            return False
        item = (
            table.currentIndex()
            if isinstance(table, QtGui.QTreeView)
            else table.currentItem()
        )
        return item is not None and self.activate(item)

    def activate(self, item: Any) -> bool:
        """Resolve the sorted row by its glyph name on the captured layer."""
        try:
            self.require_target()
            if isinstance(item, QtCore.QModelIndex):
                while item.parent().isValid():
                    item = item.parent()
                name = str(item.sibling(item.row(), self.route.glyph_column).data())
            else:
                table = getattr(self.panel, self.route.glyph_table)
                name = str(
                    value(table.item(item.row(), self.route.glyph_column), "text")
                )
            return self._show_glyph(name)
        except Exception as error:  # noqa: BLE001 - native signal boundary
            self.shell.set_status(f"Preview: {error}")
            return False

    def _show_glyph(self, name: str) -> bool:
        if name not in self.shell.identity_font:
            return False
        if self.shell.preview_kind == "tglyph":
            self.shell.preview.load(name, self.shell.identity_layer)
        else:
            self.shell.preview.set_text("/" + name)
        return True

    def load_glyph(self, name: str) -> None:
        """Show the glyph that the user clicked in a list of the page."""
        if self.shell.preview is None:
            return
        try:
            self.require_target()
            self._show_glyph(name)
        except Exception as error:  # noqa: BLE001 - native signal boundary
            self.shell.set_status(f"Preview: {error}")

    def sync_preview(self) -> None:
        """Use task-declared glyph/text bindings, never guess from unrelated controls."""
        if self.shell.preview is None or not self.is_current():
            return
        try:
            self.require_target()
            if self.route.preview_target is not None:
                name, layer = self.route.preview_target(self.panel) or ("", None)
                if name:
                    self.shell.preview.load(name, layer or self.shell.identity_layer)
            if self.route.glyph_column is not None and self.selection():
                return
            if self.route.preview_text is not None:
                self.shell.preview.set_text(self.route.preview_text(self.panel))
        except Exception as error:  # noqa: BLE001 - native signal boundary
            self.shell.set_status(f"Preview: {error}")

    def require_target(self) -> None:
        current = self.shell.package()
        if current is None or getattr(current, "id", None) != self.package_id:
            self.accepted = None
            raise ValueError(
                "The original font is no longer active. Reopen this window for the new font."
            )

    def reload(self) -> None:
        clear_warning(self.shell)
        self.require_target()
        getattr(self.panel, self.route.refresh)()
        self.baseline = fingerprint(self.content)
        self.accepted = None
        self.sync_preview()

    def preview(self) -> None:
        clear_warning(self.shell)
        self.require_target()
        self.accepted = None
        getattr(self.panel, self.route.preview)()
        self.accepted = fingerprint(self.content)
        self.sync_preview()

    def invalidate(self, *args: Any) -> None:
        self.accepted = None
        self.shell._update_actions()

    def ready(self) -> bool:
        current = self.shell.package()
        return (
            current is not None
            and getattr(current, "id", None) == self.package_id
            and self.accepted is not None
            and unchanged(self.accepted, self.content)
        )

    def apply(self) -> None:
        clear_warning(self.shell)
        getattr(self.panel, self.route.apply)()
        self.baseline = fingerprint(self.content)
        self.accepted = None

    def close(self) -> None:
        if self.panel is not None and not self._child_closed:
            result = self.panel.close()
            if result is False or not getattr(self.panel, "_close_complete", True):
                raise RuntimeError("Task panel refused to close; retry Close.")
            self._child_closed = True
        super().close()


def show(
    title: str,
    routes: tuple[Route, ...] | list[Route],
    *,
    preview: str | None = None,
    check_font: bool = False,
    parent: Any = None,
    font: Any = None,
    package: Any = None,
    tab: str | None = None,
) -> Any:
    """Open one captured-font studio; original writers retain their own guards."""
    shell = fontui.app_shell(title, preview, parent=parent, package=package)
    try:
        captured = shell.package()
        layer = getattr(captured, "master", None)
        shell.identity_layer = layer
        if preview is not None or check_font:
            font = font if font is not None else fontui.current_font()
            if font is None:
                shell.set_status("Open a font first, then reopen this tool.")
            elif not isinstance(layer, str) or not layer.strip():
                raise ValueError(
                    "This font has no active master. Select a master and reopen this window."
                )
        shell.identity_font = font
        if preview is not None and font is not None:
            factory = (
                fontui.glyph_view if preview == "tglyph" else fontui.metrics_preview
            )
            shell.set_preview(
                factory(
                    font,
                    parent=shell.widget,
                    layer=layer,
                    controls=False,
                    read_only=True,
                    hint_check=shell.hint_check,
                )
            )
        elif preview is not None:
            shell.preview_box.hide()  # no font, so no empty area above the message
            shell.preview_height = 0
        shell.discard_button = set_help(
            QtGui.QPushButton("Continue", shell.widget),
            "Continue",
            "Refreshes this tab even if it discards unsaved edits. Changes already applied to the font stay in place.",
        )
        # In the bar next to its question. It is not in ``more=`` of the tabs: the
        # fly shows those buttons all the time, and this one only when it asks.
        shell.discard_button.hide()
        shell.action_bar.insertWidget(
            shell.action_bar.indexOf(shell.refresh_button), shell.discard_button
        )
        shell.route_panels = []
        for route in routes:
            panel = shell.add_tab(
                TabSpec(
                    route.short_title or route.title,
                    lambda owner, item=route: Panel(owner, item),
                )
            )
            shell.route_panels.append(panel)
        shell.set_about(
            "FontLab App contributors · Apache 2.0\n"
            "See NOTICE for credits and individual tool licences.\n"
            "https://github.com/fontlabcom/fontlab-fontlabapp"
        )
        shell.preview_button.setText("Preview")

        def active_panel() -> Panel | None:
            current = shell.tabs.currentWidget()
            return next(
                (panel for panel in shell.route_panels if panel.widget is current), None
            )

        def discard(*args: Any) -> None:
            panel = active_panel()
            if panel and panel.route.refresh and panel.route.apply:
                panel.discard()

        shell.connect(shell.discard_button.clicked, discard)
        if tab is not None:
            names = [route.title for route in routes]
            if tab not in names:
                raise ValueError(f"Unknown task: {tab}")
            shell.tabs.setCurrentIndex(names.index(tab))

        def sync_active(*args: Any) -> None:
            panel = active_panel()
            clear_warning(shell)
            if panel:
                if shell.preview is not None:
                    options = panel.page is not None and "extras" in panel.page.areas
                    shell.preview_box.setVisible(panel.route.shows_glyphs or options)
                panel.footer_help()
                panel.show_status()
                panel.sync_preview()

        shell.connect(shell.tabs.currentChanged, sync_active)
        sync_active()
        shell.show()
    except BaseException:
        shell.close()
        raise
    return shell
