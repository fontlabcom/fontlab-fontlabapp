# this_file: src/fontlabapp/fontui/fly.py
# SPDX-License-Identifier: Apache-2.0
"""FlyWidget: the inside of every script window. The windows are in ``fly_windows``.

What: from top to bottom an optional tab strip, an optional ``TText`` preview
with its row of controls, the controls of the current tab, and the action bar
with the status text and the buttons. A script adds pages and actions; it
never makes a window, a preview, a status line or an Apply button itself.

Edits: writes go through ``FlyWidget.history(label, glyphs, ...)``. It first
calls ``core.edit_guards.require_history_scope`` and then the ``core.history``
commit path, so every write is one named Undo step on the explicit live layers
the caller passes. A refusal or a partial write never raises out of a button:
its message goes to the status text.

Use: subclass, write ``build``, then ``FlyPalette(MyTool("Name", "text")).show()``.
The layout rules are in the guide page about Fly windows.
"""

from collections.abc import Callable, Sequence
from typing import Any

from PythonQt import QtCore, QtGui

from ..qt.compact import MARGIN, SPACING, _compact_tab_page
from ..qt.help import set_help
from ..qt.polish import polish, set_primary
from ..qt.properties import value
from .fly_page import FlyPage
from .fly_windows import GLYPH_PREVIEW_HEIGHT, TEXT_PREVIEW_HEIGHT
from .hinting import hint_state_of
from .lifecycle import Owned

#: Preview kinds. The last two are the older names of the first two.
PREVIEWS = (None, "text", "glyph", "tmetrics", "tglyph")
_TEXT_KINDS = ("text", "tmetrics")
READY_TEXT = "Ready."
NO_FONT_TEXT = "Open a font first."
ABOUT_TEXT = (
    "FontLab App, shared script tools\n"
    "Source: https://github.com/fontlabcom/fontlab-fontlabapp\n"
    "Credits: FontLab App contributors. Shared window: Apache-2.0.\n"
    "See package NOTICE for component licences."
)
#: Buttons of the action bar from left to right: name, text, F1 help.
_BUTTONS = (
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
        "close",
        "Close",
        "Closes this window. Changes you applied stay in the font; a preview you did not "
        "apply is dropped.",
    ),
    (
        "apply",
        "Apply Changes",
        "Writes the previewed changes to the font as one step. Take them back with "
        "Edit > Undo. The button is off while there is nothing to write.",
    ),
)


def _offers(actions: dict[str, Any], name: str) -> bool:
    """True when a tab with these ``actions`` wants the button ``name``."""
    return callable(actions.get(name)) and name not in actions.get("in_tab", ())


def _same_font(one: Any, other: Any) -> bool:
    """Fontport may give a new object for the same open font."""
    ids = [getattr(getattr(f, "_backend", None), "font_id", None) for f in (one, other)]
    return one is other or (ids[0] is not None and ids[0] == ids[1])


def _uses_preview(page: Any) -> bool:
    """Any object with ``areas`` can be a page, so the flag may be missing."""
    return getattr(page, "uses_preview", True)


def _tab_title(text: str) -> str:
    """``text`` as Qt shows it literally: a single ``&`` would mark a shortcut and vanish."""
    return text.replace("&&", "&").replace("&", "&&")


def _owner_of(built: Any) -> Any:
    """The ``Owned`` behind a tab page, or None for a plain widget."""
    if isinstance(built, Owned):
        return built
    ref = getattr(built, "_owner_ref", None)
    return ref() if callable(ref) else None


def _tab_page(built: Any) -> None:
    """Give a tab page the tab inset: an ``Owned`` (or its root widget), else a plain wrapper's layout."""
    owner = _owner_of(built)
    if owner is not None:
        owner.as_tab_page()
    else:
        _compact_tab_page(built)


class _Pages(QtGui.QTabWidget):
    """The tab pages. The fly shows their titles in its own strip above the preview."""

    changed: Any = None

    def setTabText(self, index: int, text: str) -> None:  # noqa: N802 - Qt name
        QtGui.QTabWidget.setTabText(self, index, text)  # PythonQt has no super() here
        if self.changed is not None:
            self.changed()


class FlyWidget(Owned):
    """The inside of a script window; see the module text."""

    #: True opens at 5:3 and 70% of the screen height, False fits the content.
    #: None: big with a preview or side areas. A script may set it.
    big: bool | None = None
    #: Keys in a window of its own: Escape closes it, Return presses the blue button.
    escape_closes = return_presses = False

    def __init__(
        self,
        title: str,
        preview: str | None = None,
        tabs: Sequence[Any] = (),
        *,
        parent: Any = None,
        package: Callable[[], Any] | None = None,
        about: str = "",
    ):
        if preview not in PREVIEWS:
            raise ValueError(f"preview must be one of {PREVIEWS}, not {preview!r}")
        super().__init__(parent)
        self._say_error = self.set_status
        self.title = title
        self.preview_kind = preview
        self.preview_height = 0
        if preview is not None:
            text = preview in _TEXT_KINDS
            self.preview_height = TEXT_PREVIEW_HEIGHT if text else GLYPH_PREVIEW_HEIGHT
        self._package = package
        self.children: list[Any] = []
        self.preview: Any = None
        self.bar: Any = None
        self.on_applied: Callable[[Any], Any] | None = None
        self.refused = False  # the last action of the bar did not do its work
        self.on_close: Callable[[], Any] | None = None
        self._pages: dict[Any, Any] = {}
        self._tab_owners: dict[Any, Any] = {}
        self._actions: dict[Any, dict[str, Any]] = {}
        self._status: dict[Any, str] = {}  # the last text of each tab
        self._sync = self._updating = False
        self._primary: Any = None
        self.on_closed: Callable[[], Any] | None = None
        self._shown_font: Any = None  # of a preview that the fly made itself
        self.on_rebuilt: Callable[[], Any] | None = None  # the window sizes itself again
        self._build_frame()
        self._build_bar()
        self.about = self._build_about(about or ABOUT_TEXT)
        try:
            for spec in tabs:
                self.add_tab(spec)
            self._build_pages()
        except BaseException:
            self._drop_half_built()
            raise
        if value(self.tabs, "count"):
            self.tabs.setCurrentIndex(0)
        self._update_actions()

    # --- for scripts -----------------------------------------------------------------
    def build(self) -> None:
        """Override: add the pages and actions. It runs only while a font is open."""

    def add_page(self, title: str) -> FlyPage:
        """A new tab with up to three areas; see ``FlyPage``."""
        page = FlyPage(self.tabs, say=self.set_status)
        self._insert(page, title)
        return page

    def add_tab(self, spec: Any) -> Any:
        """Build ``spec`` into a new tab and return what ``spec.build`` returned."""
        built = spec.build(self)
        self._insert(built, spec.title)
        return built

    @property
    def font(self) -> Any:
        """The current font as a Fontport font, or None."""
        from .tmetrics import _current_font

        return _current_font()

    def _drop_half_built(self) -> None:
        """Close what a failed ``build`` left. Its own error is the one to report."""
        for close in (self.close, lambda: FlyWidget.close(self)):
            try:  # a ``close`` of the script may need what ``build`` did not make
                return close()
            except Exception:  # noqa: BLE001 - see above
                self.widget.hide()

    # --- the frame -------------------------------------------------------------------
    def _build_frame(self) -> None:
        self.layout.setContentsMargins(0, 0, 0, 0)  # the preview touches the edges
        self.layout.setSpacing(0)
        self.layout.setSizeConstraint(QtGui.QLayout.SetNoConstraint)
        self.head = QtGui.QWidget(self.widget)
        head = QtGui.QHBoxLayout(self.head)
        head.setContentsMargins(MARGIN, SPACING, MARGIN, 0)
        self.strip = QtGui.QTabBar(self.head)
        self.strip.setDrawBase(False)
        self.strip.setExpanding(False)
        head.addWidget(self.strip, 1)
        self.sidebar = QtGui.QToolButton(self.widget)
        self.sidebar.setText("Options")
        self.sidebar.setCheckable(True)
        self.sidebar.setChecked(True)
        set_help(
            self.sidebar,
            "Options",
            "Shows or hides the area at the right. Its settings apply also while it is hidden.",
        )
        self.splitter = QtGui.QSplitter(QtCore.Qt.Vertical, self.widget)
        self.splitter.setHandleWidth(1)  # a line; Qt still gives it a wide grip
        self.splitter.setChildrenCollapsible(False)
        self.preview_box = QtGui.QWidget(self.splitter)
        self.preview_layout = QtGui.QVBoxLayout(self.preview_box)
        self.preview_layout.setContentsMargins(0, 0, 0, 0)
        self.preview_layout.setSpacing(0)
        self.preview_foot = QtGui.QWidget(self.preview_box)
        self.preview_row = QtGui.QHBoxLayout(self.preview_foot)
        self.preview_row.setContentsMargins(MARGIN, SPACING, MARGIN, 0)
        self.preview_layout.addWidget(self.preview_foot)
        self.tabs = _Pages(self.splitter)
        self.tabs.setDocumentMode(True)
        value(self.tabs, "tabBar").hide()
        self.tabs.changed = self._sync_strip
        if self.preview_kind is None:
            self.preview_box.hide()
            head.addWidget(self.sidebar)
        else:
            self.preview_row.addWidget(
                self.sidebar, 0, QtCore.Qt.AlignRight | QtCore.Qt.AlignTop
            )
        self.layout.addWidget(self.head)
        self.layout.addWidget(self.splitter, 1)
        self.connect(self.strip.currentChanged, self._strip_changed)
        self.connect(self.tabs.currentChanged, lambda *args: self._tab_opened())
        self.connect(self.sidebar.toggled, lambda *args: self._show_extras())

    def _build_bar(self) -> None:
        self.action_bar = QtGui.QHBoxLayout()
        self.action_bar.setContentsMargins(MARGIN, SPACING, MARGIN, MARGIN)
        self.action_bar.setSpacing(MARGIN)
        self.status = QtGui.QLabel(READY_TEXT, self.widget)
        self.status.setWordWrap(True)
        self.status.setAccessibleName("Status")
        self.about_button = QtGui.QToolButton(self.widget)
        self.about_button.setText("i")
        self.about_button.setAutoRaise(True)
        self.about_button.setAccessibleName("About")
        set_help(self.about_button, "About", "Shows the source, authors and licence.")
        self.action_bar.addWidget(self.about_button)
        self.action_bar.addWidget(self.status, 1)
        for name, label, text in _BUTTONS:
            button = QtGui.QPushButton(label, self.widget)
            set_help(button, label, text)
            setattr(self, name + "_button", button)
            self.action_bar.addWidget(button)
        self.layout.addLayout(self.action_bar)
        self._connect_close()
        for name in ("refresh", "preview", "apply"):
            self.connect(
                getattr(self, name + "_button").clicked,
                lambda *args, action=name: self._run_action(action),
            )
        self.connect(self.about_button.clicked, lambda *args: self.show_about())

    def _connect_close(self) -> None:
        self.connect(
            self.close_button.clicked,
            lambda *args: self._run_action("close"),
            closing=True,
        )
        self._close_connection = self.connections[-1]

    def _build_about(self, text: str) -> Any:
        """The credits open in a small box at their button; a click elsewhere closes it."""
        self.about_box = QtGui.QFrame(self.widget, QtCore.Qt.Popup)
        layout = QtGui.QVBoxLayout(self.about_box)
        layout.setContentsMargins(2 * MARGIN, 2 * MARGIN, 2 * MARGIN, 2 * MARGIN)
        about = QtGui.QLabel(text, self.about_box)
        about.setWordWrap(True)
        about.setMinimumWidth(320)
        about.setTextInteractionFlags(QtCore.Qt.TextBrowserInteraction)
        about.setOpenExternalLinks(True)
        layout.addWidget(about)
        return about

    def show_about(self) -> None:
        self.about_box.adjustSize()
        corner = self.about_button.mapToGlobal(QtCore.QPoint(0, 0))
        height = value(self.about_box, "height")
        self.about_box.move(corner.x(), corner.y() - height - SPACING)
        self.about_box.show()

    def _build_pages(self) -> None:
        """Run ``build``, or say that a font is needed. Refresh then tries again."""
        if type(self).build is FlyWidget.build:
            return
        if self.package() is not None:
            self._make_preview()
            self.build()
            return
        page = self.add_page("No font")
        note = QtGui.QLabel(NO_FONT_TEXT, page.widget)
        page.process.addWidget(note)
        page.process.addStretch(1)
        self.preview_box.hide()
        self.set_actions(page, refresh=lambda: self._retry(page))
        self.status.setText(NO_FONT_TEXT)

    def _retry(self, page: Any) -> None:
        if self.package() is None:
            self.set_status(NO_FONT_TEXT)
            return
        before = list(self._pages)
        try:
            self._make_preview()
            self.build()
        except BaseException:
            for widget in [w for w in self._pages if w not in before]:
                self._remove_page(widget)
            raise
        self._remove_page(page.widget)
        self.preview_box.setVisible(
            self.preview_kind is not None or self.preview is not None
        )
        self.set_status(READY_TEXT)
        self._sync_strip()
        polish(self.widget)
        if self.on_rebuilt is not None:
            self.on_rebuilt()

    def _remove_page(self, widget: Any) -> None:
        self.tabs.removeTab(self.tabs.indexOf(widget))
        for known in (self._actions, self._pages, self._status, self._tab_owners):
            known.pop(widget, None)
        for child in [c for c in self.children if c.widget is widget]:
            self.children.remove(child)
            child.close()

    def _make_preview(self) -> None:
        if self.preview_kind not in ("text", "glyph"):
            return
        from .ttext import TText

        font = self.font
        self.set_preview(TText(font, self.preview_box, mode=self.preview_kind))
        self._shown_font = font

    def _follow_font(self) -> None:
        """Before Refresh: the preview made here shows the font that is current now."""
        old = self._shown_font
        if old is None or self.preview is None or self.preview.closed:
            return
        new = self.font
        if new is not None and not _same_font(old, new):
            self.preview.set_font(new)
            self._shown_font = new

    def _insert(self, built: Any, title: str) -> None:
        _tab_page(built)  # built inside the fly, so only now is it a tab page
        widget = self.embed(built)
        owner = _owner_of(built)
        page = owner if hasattr(owner, "areas") else getattr(owner, "page", None)
        page = page if hasattr(page, "areas") else None  # some panels have another "page"
        self._pages[widget] = page
        self._tab_owners[widget] = page or owner  # its ``uses_preview`` counts
        if page is owner and owner is not built and owner is not None:
            self.children.append(owner)  # a panel handed over the root of its page
        if page is not None:
            self._pages[widget].on_areas_changed = self._tab_changed
        self.tabs.addTab(widget, _tab_title(title))
        if value(self.tabs, "count") == 1:
            self.tabs.setCurrentIndex(0)
        self._sync_strip()
        if value(self.widget, "isVisible"):
            polish(self.widget)

    # --- tabs and areas --------------------------------------------------------------
    def _sync_strip(self) -> None:
        """Show the page titles in the strip; one page needs no strip."""
        if self._sync:
            return
        self._sync = True
        try:
            count = value(self.tabs, "count")
            while value(self.strip, "count") > count:
                self.strip.removeTab(count)
            for index in range(count):
                text = self.tabs.tabText(index)
                if index >= value(self.strip, "count"):
                    self.strip.addTab(text)
                elif self.strip.tabText(index) != text:
                    self.strip.setTabText(index, text)
            self.strip.setCurrentIndex(value(self.tabs, "currentIndex"))
            self.strip.setVisible(count > 1)
        finally:
            self._sync = False
        self._show_head()

    def _strip_changed(self, index: int) -> None:
        if not self._sync:
            self.tabs.setCurrentIndex(index)

    def _tab_opened(self) -> None:
        """The user or the script went to another tab."""
        text = self.status_of()
        built = value(self.widget, "isVisible")  # adding the first tab also opens it
        if text is None and built and self._has_font():
            text = READY_TEXT
        if text is not None:  # without a font "Open a font first." stays
            self.status.setText(text)
        self._tab_changed()
        page = self._current_page()
        if page is not None and page.on_shown is not None:
            page.on_shown()

    def _has_font(self) -> bool:
        try:
            return self.package() is not None
        except Exception:  # noqa: BLE001 - only chooses a status text
            return True

    def _tab_changed(self) -> None:
        self._sync_strip()
        self._show_extras()
        self._update_actions()

    def opens_big(self) -> bool:
        """Whether the first size is the big one; see ``big``."""
        if self.big is not None:
            return self.big
        pages = [page for page in self._pages.values() if page is not None]
        return bool(self.preview_height) or any(len(p.areas) > 1 for p in pages)

    def _current_page(self) -> Any:
        return self._pages.get(value(self.tabs, "currentWidget"))

    def _show_head(self) -> None:
        page = self._current_page()
        extras = page is not None and "extras" in page.areas
        self.sidebar.setVisible(extras)
        opted_out = any(not _uses_preview(owner) for owner in self._tab_owners.values())
        if self.preview_kind is not None and opted_out:
            owner = self._tab_owners.get(value(self.tabs, "currentWidget"))
            # The button for the extras is under the preview, so it needs the preview.
            self.preview_box.setVisible(_uses_preview(owner) or extras)
        in_head = extras and self.preview_kind is None
        self.preview_foot.setVisible(self.bar is not None or extras)
        self.head.setVisible(value(self.strip, "count") > 1 or in_head)

    def _show_extras(self) -> None:
        page = self._current_page()
        if page is not None:
            page.show_extras(bool(value(self.sidebar, "isChecked")))
        self._show_head()

    def embed(self, child: Any) -> Any:
        """Own ``child``: an ``Owned`` closes with the fly. Return its widget."""
        if isinstance(child, Owned):
            self.children.append(child)
            child._say_error = child._say_error or self._say_error
            return child.widget
        return child

    def set_about(self, text: str) -> None:
        """Set the source, credits and licence shown by the ``i`` button."""
        self.about.setText(text)

    # --- actions ---------------------------------------------------------------------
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
        more: Sequence[Any] = (),
        primary: Any = "",
    ) -> None:
        """Bind the buttons of a tab; ``ready`` must validate the accepted plan and target.

        ``more`` lists buttons that the script made for this tab, such as Export;
        the bar shows them before Refresh while the tab is active. The primary one
        is at the end. ``(button, visible)`` in ``more`` shows the button only while
        ``visible()`` is true; ``update_actions`` asks again.
        ``primary`` is the blue main button: ``"apply"``, ``"preview"``,
        ``"refresh"``, one of the ``more`` buttons, or None for no blue button.
        By default it is the first of these three that the tab offers.
        ``replaces`` lists buttons of the tab that do the same as the bar; they
        are hidden, so the window shows each action once. ``in_tab`` names actions
        (``"preview"``) that the tab offers under its own, more exact button names;
        the bar hides those buttons while the tab is active.

        ``status`` returns the task's own status text; it is shown after Apply so a
        refusal the task reports in its panel is not hidden behind "Ready.".
        ``dirty`` reports staged edits. Refresh refuses to discard them; the task
        must expose its own explicit discard/revert action. Tab switches keep state.
        """
        widget = tab.widget if isinstance(tab, Owned) else tab
        if primary == "":
            offered = {"apply": apply, "preview": preview, "refresh": refresh}
            main = [n for n, call in offered.items() if call and n not in in_tab]
            primary = main[0] if main else None
        shown_when = [item for item in more if isinstance(item, tuple)]
        more = [item[0] if isinstance(item, tuple) else item for item in more]
        for button in more:
            if self.action_bar.indexOf(button) >= 0:
                if button is not primary and button is not self._last_in_bar():
                    continue  # bound again: the button keeps its place
                self.action_bar.removeWidget(button)
            place = self.action_bar.indexOf(self.refresh_button)
            # The main action is the last one, whichever button it is.
            self.action_bar.insertWidget(-1 if button is primary else place, button)
        self._actions[widget] = {
            "refresh": refresh,
            "preview": preview,
            "apply": apply,
            "dirty": dirty,
            "ready": ready,
            "apply_label": apply_label,
            "status": status,
            "in_tab": tuple(in_tab),
            "more": tuple(more),
            "shown_when": shown_when,
            "primary": primary,
        }
        for button in replaces:
            button.hide()
            set_help(button, "In the action bar", "Use the button at the bottom.")
        self._update_actions()

    def _last_in_bar(self) -> Any:
        """The button at the end when it is not Apply: a main button from ``more=``."""
        bar = self.action_bar
        return bar.itemAt(value(bar, "count") - 1).widget()

    def update_actions(self) -> None:
        """Ask ``ready`` again, for example after an option of the current tab changed."""
        self._update_actions()

    def _update_actions(self) -> None:
        if self._updating:
            return  # ``ready`` or ``visible`` set a status text
        self._updating = True
        try:
            self._show_actions()
        finally:
            self._updating = False

    def _show_actions(self) -> None:
        actions = self._actions.get(value(self.tabs, "currentWidget"), {})
        try:
            hidden = [b for b, visible in actions.get("shown_when", ()) if not visible()]
        except Exception as error:  # noqa: BLE001 - as for a stale target below
            hidden = [b for b, _visible in actions["shown_when"]]
            self.status.setText(f"Error: {error}")
        shown = [
            button
            for button in actions.get("more", ())
            if not any(button is other for other in hidden)
        ]
        for other in self._actions.values():
            for button in other.get("more", ()):
                button.setVisible(any(button is one for one in shown))
        for name in ("refresh", "preview", "apply"):
            button = getattr(self, name + "_button")
            button.setVisible(_offers(actions, name))
            button.setEnabled(callable(actions.get(name)))
        self.apply_button.setText(actions.get("apply_label", "Apply Changes"))
        self._mark_primary(actions.get("primary"))
        ready = actions.get("ready")
        try:
            self.apply_button.setEnabled(
                callable(actions.get("apply")) and callable(ready) and bool(ready())
            )
        except Exception as error:  # noqa: BLE001 - a stale native target must disable Apply
            self.apply_button.setEnabled(False)
            self.status.setText(f"Error: {error}")

    def _mark_primary(self, primary: Any) -> None:
        """Make the main button of the current tab blue, and only that one."""
        button = primary
        if isinstance(primary, str):
            button = getattr(self, primary + "_button")
        self._primary = button
        set_primary(button or self.apply_button, button is not None, root=self.widget)

    def window_key(self, key: Any) -> bool:
        """See ``escape_closes``. A text field or the preview may take the key first."""
        qt = QtCore.Qt
        if self.escape_closes and key == qt.Key_Escape:
            if self._has_edits():
                self.set_status("Apply or revert your edits, or press Close to discard them.")
            else:
                self._run_action("close")
            return True
        button = self._primary if self.return_presses else None
        if button is None or key not in (qt.Key_Return, qt.Key_Enter):
            return False
        if value(button, "isEnabled") and value(button, "isVisible"):
            button.click()
        return True

    def _has_edits(self) -> bool:
        """True while a tab holds edits that nobody applied; closing would lose them."""
        for actions in self._actions.values():
            dirty = actions.get("dirty")
            try:
                if callable(dirty) and dirty():
                    return True
            except Exception:  # noqa: BLE001, S112 - the font of these edits is gone
                continue
        return False

    def _run_action(self, action: str) -> None:
        if action == "close":
            try:
                (self.on_close or self.close)()
            except Exception as error:  # noqa: BLE001 - contain task and Qt callback failures
                self.set_status(f"Close incomplete: {str(error).rstrip('.')}. Retry Close.")
            return
        if self.closed:
            return
        self.refused = False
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
            if action == "refresh":
                self._follow_font()
            result = callback()
            if action == "apply":
                text = actions["status"]() if callable(actions.get("status")) else ""
                if text:
                    self.set_status(text)
                if self.on_applied is not None and not self.refused:
                    self.on_applied(result)
        except Exception as error:  # noqa: BLE001 - contain task and Qt callback failures
            self.set_status(f"Error: {error}")
        finally:
            if not self.closed:
                self._update_actions()

    # --- preview and status ----------------------------------------------------------
    def set_preview(self, preview: Any) -> Any:
        """Put ``preview`` in the preview area; a ``TText`` gets its row of controls.

        It takes the place of the preview that was there, which is closed.
        """
        self._drop_preview(preview)
        self._shown_font = None  # the owner of this preview follows the font
        self.preview = preview
        index = max(self.preview_layout.indexOf(self.preview_foot), 0)
        self.preview_layout.insertWidget(index, self.embed(preview), 1)
        if getattr(type(preview), "has_bar", None) is True:
            from .ttext_bar import TTextBar

            self.bar = TTextBar(preview, self.preview_box)
            self.preview_row.insertWidget(0, self.embed(self.bar), 1)
            self._show_head()
        return preview

    def status_of(self) -> str | None:
        """The last text of the current tab, or None when nothing was said there."""
        return self._status.get(value(self.tabs, "currentWidget"))

    def _drop_preview(self, new: Any) -> None:
        """Close the row of controls and, when the fly owns it, the old preview."""
        old = self.preview if self.preview is not new else None
        for gone in (self.bar, old):
            if gone is not None and any(gone is child for child in self.children):
                self.children.remove(gone)
                gone.widget.hide()
                if not gone.closed:
                    gone.close()
        self.bar = None

    def set_status(self, text: str, tab: Any = None) -> None:
        """Show ``text`` in the action bar. Every tab keeps its own last text.

        ``tab`` is the page or widget the text belongs to, by default the current
        tab. The text of another tab appears when the user opens that tab.
        """
        widget = tab.widget if isinstance(tab, Owned) else tab
        current = value(self.tabs, "currentWidget")
        self._status[current if widget is None else widget] = text
        if widget is None or widget == current:
            self.status.setText(text)
        self._update_actions()

    # --- the font --------------------------------------------------------------------
    def package(self) -> Any:
        """The live font package the script writes to, or None."""
        if self._package is not None:
            return self._package()
        from fontlabapp.core.scripting import current_package

        return current_package()

    def current_layer(self) -> str | None:
        """The live master name the script edits: the font's current (default) master."""
        package = self.package()
        if package is None:
            self.set_status(NO_FONT_TEXT)
            return None
        return package.defaultMaster

    def hint_check(self, name: str, layer: str | None = None) -> Any:
        """The live hint state of ``name`` on ``layer`` (default: the current master), or None.

        Studios pass this as ``hint_check=`` to the embedded preview so the
        guard reads the package the script writes to.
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

        A refusal also sets ``refused``, so that a ``FlyDialog`` stays open.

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
            return self._refuse(f"Partly applied: {error}")
        except ValueError as error:
            return self._refuse(str(error))
        except (TimeoutError, RuntimeError, TypeError, KeyError) as error:
            # Scan deadline, native refusal or a missing glyph/layer in mutate:
            # report it; the app stays usable and nothing claims success.
            return self._refuse(f"Error: {error}")
        note = getattr(committed, "pending_note", "") or ""
        mismatches = getattr(committed, "mismatches", ())
        summary = (
            "Partly applied: " + "; ".join(mismatches)
            if mismatches
            else f"Updated {len(glyphs)} glyph{'s' if len(glyphs) != 1 else ''}."
        )
        self.set_status(f"{summary} {note}".strip())
        return committed

    def _refuse(self, text: str) -> None:
        self.refused = True
        self.set_status(text)

    # --- closing ---------------------------------------------------------------------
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
                self._connect_close()
            raise
        done, self.on_closed = self.on_closed, None
        if done is not None:
            done()
