# this_file: src/fontlabapp/fontui/hosting.py
# SPDX-License-Identifier: Apache-2.0
"""A Fly layout inside a dialog that a tool already owns.

What: ``host_fly`` fills a non-modal ``QDialog`` with one ``FlyWidget``, and
``open_fly`` gives the dialog its first size and place. The dialog stays the
window, so its registry, ``finished`` signal and close rules do not change.
Why: ``FlyPalette`` makes the ``FlyWidget`` the window and ``FlyDialog`` is
modal. Tools built on ``create_dialog`` or ``show_script_dialog`` need neither.
Used by the report window, the Font UI Lab tools and the single App dialogs.
"""

from typing import Any

from PythonQt import QtCore, QtGui

from ..qt.compact import MARGIN, SPACING
from ..qt.help import set_help
from ..qt.polish import focus_first, polish
from ..qt.properties import value
from .fly import FlyWidget
from .fly_windows import _fit, _keep_on_screen, _main_window, _split, available_geometry
from .hinting import package_of


class _EscapeFilter(QtGui.QWidget):
    """Escape in ``dialog`` closes it as Close does; ``QDialog`` itself would only hide it."""

    def __init__(self, dialog: Any, fly: FlyWidget) -> None:
        QtGui.QWidget.__init__(self, dialog)
        self.fly = fly
        self.hide()
        dialog.installEventFilter(self)

    def eventFilter(self, watched: Any, event: Any) -> bool:  # noqa: N802 - Qt name
        if value(event, "type") != QtCore.QEvent.KeyPress or self.fly.closed:
            return False
        return value(event, "key") == QtCore.Qt.Key_Escape and self.fly.window_key(
            QtCore.Qt.Key_Escape
        )


def host_fly(
    dialog: Any,
    title: str,
    preview: str | None = None,
    *,
    big: bool | None = None,
    about: str = "",
) -> FlyWidget:
    """Fill ``dialog`` with an empty ``FlyWidget``; add pages and a preview to it.

    ``preview`` only reserves the area: call ``add_preview`` with a view of
    the tool's own font. Nothing here needs an open font. Close closes the dialog.
    Escape does the same, unless a tab has edits that are not applied. The dialog
    must then close the fly, or delete itself as ``close_script_dialog`` does: a
    dialog that only hides keeps a preview that reads the font again.
    """
    fly = FlyWidget(title, preview, parent=dialog, about=about)
    if big is not None:
        fly.big = big
    layout = dialog.layout()
    if layout is None:  # not "or": an empty PythonQt layout is false
        layout = QtGui.QVBoxLayout(dialog)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(fly.widget, 1)
    fly.on_close = dialog.close
    fly.escape_closes = True
    fly.escape_filter = _EscapeFilter(dialog, fly)
    return fly


def add_preview(fly: FlyWidget, view: Any) -> Any:
    """``fly.set_preview(view)``; returns ``view``."""
    return fly.set_preview(view)


def open_fly(fly: FlyWidget, dialog: Any) -> None:
    """First size and position of a hosted ``fly``; call it once ``dialog`` is shown."""
    area = available_geometry(_main_window())
    _fit(fly, dialog, area)
    _keep_on_screen(dialog, area, center=True)
    _split(fly)
    focus_first(dialog)


def host_tool(
    tool: Any, content: Any, title: str, preview: str | None = "glyph"
) -> FlyWidget:
    """The Fly layout of a one-page tool; sets ``tool.fly``, ``tool.page`` and ``tool.status``."""
    tool.fly = host_fly(content, title, preview)
    tool.page = tool.fly.add_page(title)
    tool.status = tool.fly.status
    return tool.fly


def add_browser(tool: Any, browser: Any, refresh: Any) -> None:
    """Place ``browser`` (made with ``view=GlyphPane``) and bind Refresh as the main button."""
    glyphs = getattr(browser, "browser", browser)
    tool.page.inputs.addWidget(browser.widget, 1)
    add_preview(tool.fly, glyphs.preview)
    tool.fly.set_actions(tool.page, refresh=refresh, primary="refresh")


def add_text(tool: Any, label: Any, name: str, help: str) -> None:
    """Put the report ``label`` in the middle; a long text scrolls and can be copied."""
    label.setAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop)
    label.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
    label.setContentsMargins(SPACING, SPACING, SPACING, SPACING)
    label.setAccessibleName(name)
    area = QtGui.QScrollArea(tool.page.widget)
    area.setWidgetResizable(True)
    area.setWidget(label)
    set_help(label, name, help)
    tool.page.process.addWidget(area, 1)


def add_sequence(tool: Any, sequence: Any) -> None:
    """Show a ``Sequence`` as the preview: the glyphs at the top, its controls below."""
    sequence.layout.insertWidget(0, sequence.scroll, 1)
    sequence.layout.setContentsMargins(0, 0, 0, 0)
    sequence.scroll.setFrameShape(QtGui.QFrame.NoFrame)
    sequence.scroll.setBackgroundRole(QtGui.QPalette.Base)  # as the canvas in it
    foot = QtGui.QWidget(sequence.widget)
    row = QtGui.QHBoxLayout(foot)
    row.setContentsMargins(MARGIN, SPACING, MARGIN, 0)
    row.setSpacing(SPACING)
    row.addWidget(sequence.text_control, 1)
    for name in ("mode", "direction", "size", "kerning", "wrap"):
        row.addWidget(getattr(sequence, f"{name}_control"))
    sequence.text_control.setPlaceholderText("Text or /glyph names")
    sequence.text_label.hide()
    sequence.layout.insertWidget(1, foot)
    sequence.least_height = 80  # a line of text fits without a scroll bar
    sequence.refresh()
    sequence.diagnostic.setIndent(MARGIN)
    # The tool closes its sequence itself and can retry that, so the fly gets the widget only.
    tool.fly.set_preview(sequence.widget)
    tool.fly.preview = sequence


def flatten(sequence: Any, table: Any) -> None:
    """A ``Sequence`` above ``table`` in the process area, low enough for a small display."""
    line = QtGui.QHBoxLayout()  # the text and its mode share the first line
    line.addWidget(sequence.text_control, 1)
    line.addWidget(sequence.mode_control)
    sequence.layout.insertLayout(0, line)
    sequence.text_control.setPlaceholderText("Text or /glyph names")
    sequence.text_label.hide()
    sequence.scroll.setBackgroundRole(QtGui.QPalette.Base)
    sequence.least_height = 80  # a line of text fits without a scroll bar
    sequence.refresh()
    for view in (sequence.scroll, table):
        view.setMinimumHeight(48)


def choose_current(browser: Any) -> None:
    """Select the glyph that is selected in the Font window, else the first one.

    Only for the current font of FontLab; a list of another font stays unselected.
    """
    from fontlabapp.core.scripting import current_package

    from .fly_page import selected_names

    package = package_of(browser.state.font)
    if package is None or browser.state.selected:
        return
    current = current_package()
    if current is None or current.id != package.id:
        return
    known = browser.state.names
    name = next((n for n in selected_names() if n in known), known[0] if known else None)
    if name is not None:
        browser.glyph_list.setCurrentRow(list(known).index(name))
        # The first pictures of the list change its row heights, so scroll after them.
        QtCore.QTimer.singleShot(100, lambda: _show_chosen(browser))


def _show_chosen(browser: Any) -> None:
    if not browser.closed and browser.glyph_list.currentItem() is not None:
        browser.glyph_list.scrollToItem(
            browser.glyph_list.currentItem(), QtGui.QAbstractItemView.PositionAtCenter
        )


def _choose_font(browser: Any) -> None:
    """Select the current font of FontLab in a ``FontBrowser`` that has none selected."""
    from fontlabapp.core.scripting import current_package

    packages = [package_of(font) for font in browser.state.fonts]
    if browser.state.index is not None or not any(p is not None for p in packages):
        return
    current = current_package()
    for row, package in enumerate(packages):
        if current is not None and package is not None and package.id == current.id:
            browser.font_list.setCurrentRow(row)
            return


def open_tool(tool: Any) -> None:
    """After ``create_dialog``: the current font and glyph in the lists, then the first size."""
    browser = getattr(tool, "browser", None)
    if browser is not None:
        glyphs = getattr(browser, "browser", browser)
        if glyphs is not browser:
            _choose_font(browser)
        choose_current(glyphs)
    open_fly(tool.fly, tool.owned.widget)


def leave_tool(tool: Any) -> None:
    """After the release of ``tool``: drop its layout and what the layout refers to."""
    fly = getattr(tool, "fly", None)  # None if the build failed before the layout
    if fly is not None:
        fly.preview = fly.on_close = None
    tool.fly = tool.page = None


def show_view(fly: FlyWidget, view: Any) -> None:
    """Use ``view``, a ``TText`` that owns the window, as the preview of ``fly``.

    ``set_preview`` takes the whole widget of a view; here that is the window, so
    only its canvas moves. Status texts of the view go to the action bar.
    """
    from .ttext_bar import TTextBar

    fly.bar = TTextBar(view, fly.preview_box)
    fly.preview_layout.insertWidget(0, view.canvas, 1)
    fly.preview_row.insertWidget(0, fly.embed(fly.bar), 1)
    fly.preview = view
    view.diagnostic.hide()
    view.diagnostic = fly.status
    fly._show_head()


def favour_preview(fly: FlyWidget) -> None:
    """Give the preview all the height that the controls below it do not need."""
    extent = value(fly.splitter, "height") - value(fly.splitter, "handleWidth")
    need = value(fly.tabs, "minimumSizeHint").height()
    fly.splitter.setSizes([extent - need, need])
    fly.splitter.setStretchFactor(1, 0)
    fly.preview.reflow()


def reopen_fly(fly: FlyWidget, dialog: Any) -> None:
    """Place a ``dialog`` that restored its own saved size; the size stays."""
    area = available_geometry(_main_window())
    polish(fly.widget)
    _keep_on_screen(dialog, area, center=True)
    _split(fly)
    focus_first(dialog)


def show_owned(
    owner: Any, title: str, layout: Any, preview: str | None = "glyph", *, big: bool | None = None
) -> None:
    """Show the window of an ``Owned`` tool; ``layout(owner, page)`` fills its one Fly page.

    What the page does not take, such as notes and a second Close button, is hidden.
    """
    fly = owner.fly = host_fly(owner.widget, title, preview, big=big)
    page = owner.page = fly.add_page(title)
    layout(owner, page)
    for child in owner.widget.children():
        if child.isWidgetType() and not child.isWindow() and child != fly.widget:
            child.hide()
    owner.widget.show()
    open_fly(fly, owner.widget)


def show_hosted(kind: Any, key: str, layout: Any) -> Any:
    """``show_script_dialog`` for a window that ``layout(window)`` puts into a Fly page.

    ``layout`` sets ``window.fly``. A window that refuses to close comes back as it is.
    """
    from fontlabapp.core.scripting import show_script_dialog

    made = []

    def build(parent: Any) -> Any:
        window = kind(parent)
        try:
            layout(window)
        except BaseException:
            window.close()
            raise
        made.append(window)
        return window

    window = show_script_dialog(build, key)
    if made:
        open_fly(window.fly, window)
    return window


def __getattr__(name: str) -> Any:
    """``GlyphPane`` on first use: it needs Fontport, and the rest here does not."""
    if name != "GlyphPane":
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from ._glyph_pane import GlyphPane

    return GlyphPane
