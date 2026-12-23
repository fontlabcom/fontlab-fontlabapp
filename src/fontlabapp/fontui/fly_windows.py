# this_file: src/fontlabapp/fontui/fly_windows.py
# SPDX-License-Identifier: Apache-2.0
"""The two windows of a ``FlyWidget``: ``FlyPalette`` floats, ``FlyDialog`` is modal.

What: they own the window flags, the title, the first size and the position.
The ``FlyWidget`` owns everything inside. A palette turns the root of its
FlyWidget into the window; a dialog puts the root into a ``QDialog``.
Used by scripts, and by ``appshell.AppShell.show`` for the studios.
"""

from typing import Any

from PythonQt import QtCore, QtGui

from ..qt.compact import MARGIN
from ..qt.polish import focus_first, polish
from ..qt.properties import value

# The window opens as large as its content needs, at most this share of the screen.
WIDTH_SHARE = 0.8
HEIGHT_SHARE = 0.75
# First height of the preview, px, and the least width that shows a line of text.
TEXT_PREVIEW_HEIGHT, GLYPH_PREVIEW_HEIGHT = 200, 260
PREVIEW_WIDTH = 560
# A big window opens at 5:3 and this share of the height of the screen.
_BIG_HEIGHT, _BIG_ASPECT = 0.7, 5 / 3
_BIG_PREVIEW = 0.4  # share of the preview, as in FontLab's Actions dialog


def _main_window() -> Any:
    """A parentless window has no useful screen of its own before show()."""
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


def _screen_height(widget: Any, area: Any) -> int:
    """Full height of the screen of ``widget``; ``area`` is its available part."""
    screen = getattr(widget, "screen", None)
    current = screen() if callable(screen) else screen
    if current is not None:
        full = value(current, "geometry") if hasattr(current, "geometry") else area
    elif hasattr(QtGui.QApplication, "desktop"):
        full = QtGui.QApplication.desktop().screenGeometry(widget)
    else:
        full = value(value(QtGui.QApplication, "primaryScreen"), "geometry")
    return max(full.height(), area.height())


def _big_size(widget: Any, area: Any) -> tuple[int, int]:
    """5:3 at 70% of the screen height; smaller, still 5:3, on a narrow screen."""
    height = min(_screen_height(widget, area) * _BIG_HEIGHT, area.height())
    height = min(height, area.width() / _BIG_ASPECT)
    return round(height * _BIG_ASPECT), round(height)


def _fit(fly: Any, window: Any, area: Any) -> None:
    """Resize ``window`` to the content of ``fly`` within the screen limits."""
    polish(fly.widget)
    fly.layout.activate()
    controls = value(fly.tabs, "sizeHint").expandedTo(
        value(fly.tabs, "minimumSizeHint")
    )
    around = value(fly.widget, "sizeHint").height()
    around -= value(fly.splitter, "sizeHint").height()
    # A tab strip caps its own hint even when the titles need more room.
    width = max(controls.width(), value(fly.strip, "sizeHint").width() + 2 * MARGIN)
    # The action bar and the row under the preview may need more than the controls.
    width = max(width, value(fly.widget, "minimumSizeHint").width())
    height = controls.height() + around
    if fly.preview_height:
        width = max(width, PREVIEW_WIDTH)
        height += fly.preview_height + value(fly.splitter, "handleWidth")
    else:
        whole = value(fly.widget, "sizeHint").expandedTo(
            value(fly.widget, "minimumSizeHint")
        )
        width, height = max(width, whole.width()), whole.height()
    if fly.opens_big():
        least = value(fly.widget, "minimumSizeHint")
        width, height = _big_size(_main_window() or window, area)
        window.resize(
            min(max(width, least.width()), area.width()),
            min(max(height, least.height()), area.height()),
        )
        return
    window.resize(
        min(width, int(area.width() * WIDTH_SHARE)),
        min(height, int(area.height() * HEIGHT_SHARE)),
    )


def _split(fly: Any) -> None:
    """Give the preview its first height; both parts then grow with the window."""
    if fly.opens_big():
        width = value(fly.widget, "width") - 2 * MARGIN
        for page in fly._pages.values():
            if page is not None:
                page.share_width(width)
    if not fly.preview_height:
        return
    extent = value(fly.splitter, "height") - value(fly.splitter, "handleWidth")
    share = int(extent * _BIG_PREVIEW) if fly.opens_big() else 0
    view = min(max(fly.preview_height, share), extent // 2)
    fly.splitter.setSizes([view, extent - view])
    fly.splitter.setStretchFactor(0, 1)
    fly.splitter.setStretchFactor(1, 1)
    reflow = getattr(fly.preview, "reflow", None)
    if callable(reflow):
        reflow()  # now, or the text flashes in a narrow column first


def _keep_on_screen(window: Any, area: Any, *, center: bool = False) -> None:
    """Move and, when needed, shrink the window so its whole frame is on the screen."""
    geometry = value(window, "geometry")
    frame = value(window, "frameGeometry")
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
        max(x, area.x() + left), area.x() + area.width() - width - extra_width + left
    )
    y = min(
        max(y, area.y() + top), area.y() + area.height() - height - extra_height + top
    )
    window.setGeometry(x, y, width, height)


class FlyPalette:
    """A floating, non-modal window for ``fly``. ``fly.widget`` is the window itself.

    It floats above document windows like FontLab's own panels, which also use
    Qt::Tool. On macOS these hide when FontLab loses the focus. A ``fly`` that
    has a parent widget stays embedded; ``show`` then only sizes and shows it.
    """

    def __init__(self, fly: Any, *, escape: bool = False):
        """``escape``: the Escape key closes the window, as in a dialog."""
        self.fly, self.widget = fly, fly.widget
        fly.escape_closes = escape or fly.escape_closes
        self._shown = False

    def show(self) -> Any:
        """First fit the window to its content; later only keep it on the screen."""
        first, self._shown = not self._shown, True
        embedded = value(self.widget, "parentWidget") is not None
        area = available_geometry(
            self.widget if embedded or not first else _main_window()
        )
        self.widget.setWindowTitle(self.fly.title)
        if first:
            if not embedded:
                self.widget.setWindowFlags(QtCore.Qt.Tool)
            _fit(self.fly, self.widget, area)
        self.widget.show()
        if first:
            _fit(self.fly, self.widget, area)  # some hints are exact only when shown
        _keep_on_screen(self.widget, area, center=first)
        if first:
            _split(self.fly)
            self.fly.on_rebuilt = self._refit
            if value(self.widget, "isWindow"):
                self.widget.raise_()
                self.widget.activateWindow()  # F1 help needs a focused control here
                focus_first(self.widget)
        return self.fly

    def _refit(self) -> None:
        """The first size was for the "No font" note; now the pages are there."""
        area = available_geometry(self.widget)
        _fit(self.fly, self.widget, area)
        _keep_on_screen(self.widget, area)
        _split(self.fly)

    def close(self) -> None:
        self.fly.close()


class FlyDialog:
    """A modal window for ``fly``: ask once, then go on.

    Close becomes Cancel. When the main action of the fly ends without an error,
    the dialog closes; ``exec_()`` returns True and ``result`` holds what the
    action returned. An action that returns False, or whose ``history`` was
    refused, keeps the dialog open.
    """

    def __init__(self, fly: Any, parent: Any = None):
        self.fly = fly
        self.result: Any = None
        self.accepted = False
        self.window = QtGui.QDialog(parent or _main_window())
        self.window.setWindowTitle(fly.title)
        layout = QtGui.QVBoxLayout(self.window)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(fly.widget)
        fly.close_button.setText("Cancel")
        fly._update_actions()  # now Return presses the main button of the dialog
        fly.on_applied = self._applied
        fly.on_close = self.window.reject

    def _applied(self, result: Any) -> None:
        if result is False:
            return
        self.result, self.accepted = result, True
        self.window.accept()

    def prepare(self) -> None:
        """Size and place the window. ``exec_`` calls it; tests call it alone."""
        area = available_geometry(_main_window())
        _fit(self.fly, self.window, area)
        _keep_on_screen(self.window, area, center=True)
        _split(self.fly)
        focus_first(self.window)

    def exec_(self) -> bool:
        """Run the dialog, then close the fly. True when the user confirmed."""
        try:
            self.prepare()
            run = getattr(self.window, "exec_", None) or getattr(self.window, "exec")
            run()
        finally:
            self.close()
        return self.accepted

    def close(self) -> None:
        self.fly.on_close = self.fly.on_applied = None
        try:
            self.fly.close()
        finally:
            self.window.deleteLater()
