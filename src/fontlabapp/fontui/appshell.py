# this_file: src/fontlabapp/fontui/appshell.py
# SPDX-License-Identifier: Apache-2.0
"""AppShell: a ``FlyWidget`` that opens in its own ``FlyPalette``.

What: the older name for the window of a studio. The layout, the preview and
the actions are in ``fly.FlyWidget``; the window is in ``fly_windows``.
Why it stays: the studios and scripts in other packages open their tabs with
``shell = show_app("Kerning Studio", preview="tmetrics", tabs=[TabSpec(...)])``.
A tab spec is any object with ``title`` and ``build(shell)``; ``build`` returns
an ``Owned`` (closed with the shell) or a plain widget.
"""

from collections.abc import Callable, Sequence
from typing import Any

from PythonQt import QtGui

from .fly import NO_FONT_TEXT, READY_TEXT, FlyWidget
from .fly_windows import FlyPalette, available_geometry

__all__ = ["NO_FONT_TEXT", "READY_TEXT", "AppShell", "available_geometry", "show_app"]


class AppShell(FlyWidget):
    """A ``FlyWidget`` with ``show()``; see the module text."""

    _window: Any = None

    def show(self) -> None:
        """Open the window, or bring it back; with a parent, show it in the parent."""
        if self._window is None:
            self._window = FlyPalette(self)
        self._window.show()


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
        page = shell.add_page("No font")
        text = f"{NO_FONT_TEXT} Then open {title} again."
        page.process.addWidget(QtGui.QLabel(text, page.widget))
        page.process.addStretch(1)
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
