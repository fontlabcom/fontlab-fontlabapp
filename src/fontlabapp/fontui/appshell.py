# this_file: src/fontlabapp/fontui/appshell.py
# SPDX-License-Identifier: Apache-2.0
"""AppShell: the window every studio app shares.

What: one owned window with a resizable splitter, a tab per task, an optional
embedded preview (TGlyph on the right, or TMetrics on top) and a status line.
The shell owns the content-driven initial window size and title; embedded
widgets never size or title themselves. Later user resizing is retained.

Edits: host-mode tab writes go through ``AppShell.history(label, glyphs, ...)``.
It first calls ``core.edit_guards.require_history_scope`` and then the existing
``core.history`` commit path, so every write is one named Undo step on the
explicit live layers the caller passes. A refusal or a partial write never
raises out of a button: its message goes to the status line.

Use: ``shell = show_app("Kerning Studio", preview="tmetrics", tabs=[TabSpec(...)])``.
A tab spec is any object with ``title`` and ``build(shell)``; ``build`` returns
an ``Owned`` (closed with the shell) or a plain widget.
"""

from collections.abc import Callable, Sequence
from typing import Any

from PythonQt import QtCore, QtGui

from ..qt.properties import value
from .hinting import hint_state_of
from ..qt.compact import MARGIN, _compact_tab_page
from ..qt.help import set_help
from ..qt.polish import focus_first, polish
from .lifecycle import Owned

PREVIEWS = ("tglyph", "tmetrics", None)
# The window opens as large as its content needs, at most this share of the screen.
WIDTH_SHARE = 0.8
HEIGHT_SHARE = 0.75
# First size of a preview pane, px: the text line on top, or the glyph at the right.
TEXT_PREVIEW_HEIGHT, TEXT_PREVIEW_WIDTH = 200, 560
GLYPH_PREVIEW_WIDTH, GLYPH_PREVIEW_HEIGHT = 340, 380
READY_TEXT = "Ready."
NO_FONT_TEXT = "Open a font first."
#: Footer buttons: name, text, F1 help. The first two sit left, the last two right.
_FOOTER = (
    (
        "refresh",
        "Refresh",
        "Reads the font and your glyph selection again. Your settings stay as they are. "
        "Use it after you select other glyphs or change the font outside this window.",
    ),
    (
        "preview",
        "Preview Changes",
        "Shows in the table what the current settings would do. The font does not change "
        "until you apply.",
    ),
    (
        "apply",
        "Apply Changes",
        "Writes the previewed changes to the font as one step. Take them back with "
        "Edit > Undo. The button is off while there is nothing to write.",
    ),
    (
        "close",
        "Close",
        "Closes this window. Changes you applied stay in the font; a preview you did not "
        "apply is dropped.",
    ),
)


def _main_window() -> Any:
    """A parentless studio has no useful screen of its own before show()."""
    try:
        from fontlab import MainWindow
    except ImportError:
        return None
    return MainWindow()


def available_geometry(widget: Any) -> Any:
    """The available rectangle on the widget's screen, or the primary screen."""
    screen = getattr(widget, "screen", None)
    current = screen() if callable(screen) else screen
    if current is not None:
        # FontLab 9 for Windows exposes QScreen.availableGeometry as a QRect value.
        return value(current, "availableGeometry")
    if hasattr(QtGui.QApplication, "desktop"):
        desktop = QtGui.QApplication.desktop()
        if widget is None:
            return desktop.availableGeometry()
        return desktop.availableGeometry(widget)
    return value(value(QtGui.QApplication, "primaryScreen"), "availableGeometry")


def _offers(actions: dict[str, Any], name: str) -> bool:
    """True when a tab with these ``actions`` wants the footer button ``name``."""
    return callable(actions.get(name)) and name not in actions.get("in_tab", ())


def _tab_title(text: str) -> str:
    """``text`` as Qt shows it literally: a single ``&`` would mark a shortcut and vanish."""
    return text.replace("&&", "&").replace("&", "&&")


def _tab_page(built: Any) -> None:
    """Give a tab page the tab inset: an ``Owned`` (or its root widget), else a plain wrapper's layout."""
    owner = built if isinstance(built, Owned) else None
    if owner is None:
        ref = getattr(built, "_owner_ref", None)
        owner = ref() if callable(ref) else None
    if owner is not None:
        owner.as_tab_page()
    else:
        _compact_tab_page(built)


class AppShell(Owned):
    """The shared studio window; see the module text."""

    def __init__(
        self,
        title: str,
        preview: str | None = None,
        tabs: Sequence[Any] = (),
        *,
        parent: Any = None,
        package: Callable[[], Any] | None = None,
    ):
        if preview not in PREVIEWS:
            raise ValueError(f"preview must be one of {PREVIEWS}, not {preview!r}")
        super().__init__(parent)
        self.title = title
        self.layout.setSizeConstraint(QtGui.QLayout.SetNoConstraint)
        self.preview_kind = preview
        self._package = package
        self.children: list[Any] = []
        self.preview: Any = None
        self._shown = False
        self._actions: dict[Any, dict[str, Any]] = {}
        orientation = (
            QtCore.Qt.Vertical if preview == "tmetrics" else QtCore.Qt.Horizontal
        )
        self.splitter = QtGui.QSplitter(orientation, self.widget)
        self.splitter.setChildrenCollapsible(False)
        self.tabs = QtGui.QTabWidget(self.splitter)
        self.preview_box = QtGui.QWidget(self.splitter)
        self.preview_layout = QtGui.QVBoxLayout(self.preview_box)
        self.preview_layout.setContentsMargins(0, 0, 0, 0)
        if preview == "tmetrics":
            self.splitter.insertWidget(0, self.preview_box)
        if preview is None:
            self.preview_box.hide()
        self.status = QtGui.QLabel(READY_TEXT, self.widget)
        self.status.setWordWrap(True)
        self.status.setAccessibleName("Status")
        self.layout.addWidget(self.splitter, 1)
        self.layout.addWidget(self.status)
        self.about = QtGui.QLabel(
            "FontLab App — shared studio tools\n"
            "Source: https://github.com/fontlabcom/fontlab-fontlabapp\n"
            "Credits: FontLab App contributors. Shared shell: Apache-2.0.\nSee package NOTICE for component licences.\n"
            "Choose a task tab for its controls and help.",
            self.tabs,
        )
        self.about.setWordWrap(True)
        self.about.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        self.about.setAlignment(QtCore.Qt.AlignTop)
        self.tabs.addTab(self.about, "About")
        row = QtGui.QHBoxLayout()
        for name, label, text in _FOOTER:
            button = QtGui.QPushButton(label, self.widget)
            set_help(button, label, text)
            setattr(self, name + "_button", button)
            if name == "apply":
                row.addStretch(1)
            row.addWidget(button)
        self.connect(
            self.close_button.clicked,
            lambda *args: self._run_action("close"),
            closing=True,
        )
        self._close_connection = self.connections[-1]
        for name in ("refresh", "preview", "apply"):
            self.connect(
                getattr(self, name + "_button").clicked,
                lambda *args, action=name: self._run_action(action),
            )
        self.layout.addLayout(row)
        self.connect(self.tabs.currentChanged, lambda *args: self._update_actions())
        for spec in tabs:
            self.add_tab(spec)
        if tabs:
            self.tabs.setCurrentIndex(0)
        self._update_actions()

    def embed(self, child: Any) -> Any:
        """Own ``child``: an ``Owned`` closes with the shell. Return its widget."""
        if isinstance(child, Owned):
            self.children.append(child)
            return child.widget
        return child

    def add_tab(self, spec: Any) -> Any:
        """Build ``spec`` into a new tab and return what ``spec.build`` returned."""
        built = spec.build(self)
        _tab_page(built)  # built inside the shell widget, so only now is it a tab page
        self.tabs.insertTab(
            self.tabs.indexOf(self.about), self.embed(built), _tab_title(spec.title)
        )
        if self._shown:
            polish(self.widget)
        if value(self.tabs, "count") == 2:
            self.tabs.setCurrentIndex(0)
        return built

    def set_about(self, text: str) -> None:
        """Set task help, source links and credits without changing task-tab state."""
        self.about.setText(text)

    def set_actions(
        self,
        tab: Any,
        *,
        refresh: Any = None,
        preview: Any = None,
        apply: Any = None,
        dirty: Any = None,
        ready: Any = None,
        apply_label: str = "Apply Changes",
        status: Any = None,
        replaces: Sequence[Any] = (),
        in_tab: Sequence[str] = (),
    ) -> None:
        """Bind explicit task actions; ``ready`` must validate the accepted plan and target.

        ``replaces`` lists buttons of the tab that do the same as the footer; they
        are hidden, so the window shows each action once. ``in_tab`` names actions
        (``"preview"``) that the tab offers under its own, more exact button names;
        the footer hides those buttons while the tab is active.

        ``status`` returns the task's own status text; it is shown after Apply so a
        refusal the task reports in its panel is not hidden behind "Ready.".
        ``dirty`` reports staged edits. Refresh refuses to discard them; the task
        must expose its own explicit discard/revert action. Tab switches keep state.
        """
        widget = tab.widget if isinstance(tab, Owned) else tab
        self._actions[widget] = {
            "refresh": refresh,
            "preview": preview,
            "apply": apply,
            "dirty": dirty,
            "ready": ready,
            "apply_label": apply_label,
            "status": status,
            "in_tab": tuple(in_tab),
        }
        for button in replaces:
            button.hide()
            set_help(button, "In the footer", "Use the button below the tabs.")
        self._update_actions()

    def _update_actions(self) -> None:
        actions = self._actions.get(value(self.tabs, "currentWidget"), {})
        for name in ("refresh", "preview", "apply"):
            button = getattr(self, name + "_button")
            button.setVisible(_offers(actions, name))
            button.setEnabled(callable(actions.get(name)))
        self.apply_button.setText(actions.get("apply_label", "Apply Changes"))
        ready = actions.get("ready")
        try:
            self.apply_button.setEnabled(
                callable(actions.get("apply")) and callable(ready) and bool(ready())
            )
        except Exception as error:  # noqa: BLE001 - a stale native target must disable Apply
            self.apply_button.setEnabled(False)
            self.status.setText(f"Error: {error}")

    def _run_action(self, action: str) -> None:
        if action == "close":
            try:
                self.close()
            except Exception as error:  # noqa: BLE001 - contain task and Qt callback failures
                self.set_status(f"Close incomplete: {error}. Retry Close.")
            return
        if self.closed:
            return
        actions = self._actions.get(value(self.tabs, "currentWidget"), {})
        callback = actions.get(action)
        if not callable(callback):
            return
        try:
            if action == "refresh" and actions.get("dirty") and actions["dirty"]():
                self.set_status("Apply or revert your edits before refreshing.")
                return
            if action == "apply" and (
                not actions.get("ready") or not actions["ready"]()
            ):
                self.set_status("Preview again after changing the settings or font.")
                return
            callback()
            if action == "apply" and callable(actions.get("status")):
                text = actions["status"]()
                if text:
                    self.set_status(text)
        except Exception as error:  # noqa: BLE001 - contain task and Qt callback failures
            self.set_status(f"Error: {error}")
        finally:
            self._update_actions()

    def set_preview(self, preview: Any) -> Any:
        """Embed the preview widget (TGlyph or TMetrics) in the preview pane."""
        self.preview = preview
        self.preview_layout.addWidget(self.embed(preview))
        return preview

    def set_status(self, text: str) -> None:
        self.status.setText(text)
        self._update_actions()

    def package(self) -> Any:
        """The live font package the shell writes to, or None."""
        if self._package is not None:
            return self._package()
        from fontlabapp.core.scripting import current_package

        return current_package()

    def current_layer(self) -> str | None:
        """The live master name the app edits: the font's current (default) master."""
        package = self.package()
        if package is None:
            self.set_status(NO_FONT_TEXT)
            return None
        return package.defaultMaster

    def hint_check(self, name: str, layer: str | None = None) -> Any:
        """The live hint state of ``name`` on ``layer`` (default: the current master), or None.

        Studios pass this as ``hint_check=`` to the embedded TMetrics/TGlyph so
        the guard reads the package the shell writes to.
        """
        return hint_state_of(self.package(), name, layer)

    def history(
        self,
        label: str,
        glyphs: Sequence[Any],
        mutate: Callable[[], Any],
        *,
        layers: Sequence[Any],
        read_back: Callable[[], Sequence[str]] | None = None,
        operation: str = "geometry",
        native: Any = None,
        allow_bases: bool = False,
        retain: Sequence[Any] = (),
        window: int | None = None,
    ) -> Any:
        """One named Undo step over explicit live ``layers``; None when refused.

        ``allow_bases=True`` is the user's "Edit bases of auto glyphs anyway"
        opt-in; by default geometry writes to a base of an auto glyph are refused.
        ``retain`` lists native objects the write removes that Undo must keep
        (for example ejected components, fl#7641); empty keeps the plain
        two-argument notification. ``window`` (a destination package object
        id) adds the shared commit's Font-window and no-open-editors guards,
        as a write into a font that is not the shell's own needs (Layer
        Manager's Copy Layers From Font); None, the default, adds none.

        ``require_history_scope(glyphs)`` refuses before any write when the
        Glyph window would undo only part of it. Refusals, partial writes,
        scan timeouts and native/lookup errors are shown in the status line instead of raising.
        """
        import fontlabapp.core.history.glyphs as history
        from fontlabapp.core.edit_guards import require_history_scope

        try:
            require_history_scope(glyphs, creates=False, native=native)
            committed = history.commit(
                label,
                layers,
                glyphs,
                mutate,
                operation=operation,
                facts=history.scan_auto_facts(self.package()),
                read_back=read_back,
                native=native,
                allow_bases=allow_bases,
                retain=retain,
                window=window,
            )
        except history.PartialWriteError as error:
            self.set_status(f"Partly applied: {error}")
            return None
        except ValueError as error:
            self.set_status(str(error))
            return None
        except (TimeoutError, RuntimeError, TypeError, KeyError) as error:
            # Scan deadline, native refusal or a missing glyph/layer in mutate:
            # report it; the app stays usable and nothing claims success.
            self.set_status(f"Error: {error}")
            return None
        note = getattr(committed, "pending_note", "") or ""
        mismatches = getattr(committed, "mismatches", ())
        summary = (
            "Partly applied: " + "; ".join(mismatches)
            if mismatches
            else f"Updated {len(glyphs)} glyph{'s' if len(glyphs) != 1 else ''}."
        )
        self.set_status(f"{summary} {note}".strip())
        return committed

    def show(self) -> None:
        """First fit the window to its content; later only keep it on the screen."""
        anchor = self.widget
        if not self._shown and value(self.widget, "parentWidget") is None:
            anchor = _main_window()
        area = available_geometry(anchor)
        self.widget.setWindowTitle(self.title)
        first, self._shown = not self._shown, True
        if first:
            self._first_size(area)
        self.widget.show()
        self._keep_on_screen(area, center=first)
        if first and self.preview_kind is not None:
            self._first_split()
            reflow = getattr(self.preview, "reflow", None)
            if callable(reflow):
                reflow()  # now, or the text flashes in a narrow column first
        if first and value(self.widget, "isWindow"):
            self.widget.raise_()
            self.widget.activateWindow()  # F1 help needs a focused control here
            focus_first(self.widget)

    def _first_size(self, area: Any) -> None:
        """Fit the content within the screen limits.

        A standalone studio floats above document windows like FontLab's
        MetricsPanel and WidgetTTH, which also use Qt::Tool. On macOS these
        panels hide when FontLab loses focus and have no zoom button.
        Task dialogs such as Merge Layers use Qt::Dialog instead.
        """
        if value(self.widget, "parentWidget") is None:
            self.widget.setWindowFlags(QtCore.Qt.Tool)
        polish(self.widget)
        self.layout.activate()
        size = value(self.widget, "sizeHint")
        tabs = value(self.tabs, "sizeHint").expandedTo(
            value(self.tabs, "minimumSizeHint")
        )
        extra = value(self.splitter, "handleWidth")
        around = size.height() - value(self.splitter, "sizeHint").height()
        # QTabWidget caps its own hint even when the tab bar needs more room.
        bar = value(self.tabs, "tabBar")
        self._bar_width = value(bar, "sizeHint").width()
        width = max(tabs.width(), self._bar_width) + 2 * MARGIN
        height = tabs.height() + around
        if self.preview_kind == "tmetrics":
            width = max(width, TEXT_PREVIEW_WIDTH)
            height += TEXT_PREVIEW_HEIGHT + extra
        elif self.preview_kind == "tglyph":
            width += GLYPH_PREVIEW_WIDTH + extra
            height = max(height, GLYPH_PREVIEW_HEIGHT + around)
        self.widget.resize(
            min(width, int(area.width() * WIDTH_SHARE)),
            min(height, int(area.height() * HEIGHT_SHARE)),
        )

    def _first_split(self) -> None:
        """Preview at its own size; the controls get the rest, also when the user resizes."""
        text = self.preview_kind == "tmetrics"
        extent = value(self.splitter, "height" if text else "width")
        extent -= value(self.splitter, "handleWidth")
        wanted = TEXT_PREVIEW_HEIGHT if text else GLYPH_PREVIEW_WIDTH
        view = min(wanted, extent // 2)
        if not text:
            view = min(view, max(1, extent - self._bar_width))
        self.splitter.setSizes([view, extent - view] if text else [extent - view, view])
        preview = 0 if text else 1
        self.splitter.setStretchFactor(preview, 1)
        self.splitter.setStretchFactor(1 - preview, 1)

    def _keep_on_screen(self, area: Any, *, center: bool = False) -> None:
        """Move and, when needed, shrink the window so its whole frame is on the screen."""
        geometry = value(self.widget, "geometry")
        frame = value(self.widget, "frameGeometry")
        left, top = geometry.x() - frame.x(), geometry.y() - frame.y()
        extra_width = frame.width() - geometry.width()
        extra_height = frame.height() - geometry.height()
        width = min(geometry.width(), max(1, area.width() - extra_width))
        height = min(geometry.height(), max(1, area.height() - extra_height))
        x, y = geometry.x(), geometry.y()
        if center:
            x = area.x() + (area.width() - width) // 2
            y = area.y() + (area.height() - height - extra_height) // 3 + top
        x = min(
            max(x, area.x() + left),
            area.x() + area.width() - width - extra_width + left,
        )
        y = min(
            max(y, area.y() + top),
            area.y() + area.height() - height - extra_height + top,
        )
        self.widget.setGeometry(x, y, width, height)

    def close(self) -> None:
        self.closed = True
        if self._closing:
            raise RuntimeError("Owned cleanup is already in progress")
        self._closing = True
        try:
            while self.children:
                child = self.children[-1]
                child.close()
                if not getattr(child, "_close_complete", True):
                    raise RuntimeError("Child cleanup is incomplete; owner retained")
                self.children.pop()
        except BaseException as error:
            self._close_error = error
            raise
        finally:
            self._closing = False
        try:
            super().close()
        except BaseException:
            if self._close_connection not in self.connections and not self.destroying:
                self.connect(
                    self.close_button.clicked,
                    lambda *args: self._run_action("close"),
                    closing=True,
                )
                self._close_connection = self.connections[-1]
            raise


def _no_font_window(
    title: str, package: Callable[[], Any], parent: Any = None
) -> AppShell | None:
    """Show ``title`` with only the no-font message; None when ``package()`` has a font.

    For studios that read the font while they build their tabs.
    """
    if package() is not None:
        return None
    shell = AppShell(title, parent=parent, package=package)
    try:
        shell.tabs.setTabText(0, "No font")
        shell.set_about(f"{NO_FONT_TEXT} Then open {title} again.")
        shell.set_status(NO_FONT_TEXT)
        shell.show()
    except BaseException:
        shell.close()
        raise
    return shell


def show_app(
    title: str,
    preview: str | None = None,
    tabs: Sequence[Any] = (),
    *,
    parent: Any = None,
    package: Callable[[], Any] | None = None,
) -> AppShell:
    """Build, size, title and show an ``AppShell``; return it."""
    shell = AppShell(title, preview, tabs, parent=parent, package=package)
    shell.show()
    return shell
