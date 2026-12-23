# this_file: src/fontlabapp/ui/__init__.py
"""Owned UI factories for FontLab windows and widgets.

Usage inside FontLab::

    from fly.ap.ui import create_widget
    from fly.qt import QtGui
    main = ...  # an existing FontLab main window
    owned = create_widget(main, build=lambda parent: QtGui.QLabel(parent))
    print(owned.widget.isVisible())
    owned.close()
"""

from importlib import import_module
from typing import Any

__all__ = [
    "DETAIL",
    "FILLED",
    "FlyDialog",
    "FlyPage",
    "FlyPalette",
    "FlyWidget",
    "GlyphInput",
    "Line",
    "MasterInput",
    "OwnedWidget",
    "SPACING",
    "TText",
    "TextStyle",
    "compact",
    "compact_dialog",
    "compact_layout",
    "controls_box",
    "create_dialog",
    "create_panel",
    "create_widget",
    "escape_help",
    "frameless",
    "host_fly",
    "missing_help",
    "open_fly",
    "polish",
    "set_help",
    "set_primary",
    "split_view",
]
_EXPORTS = {
    "DETAIL": "fontlabapp.fontui.ttext_model",
    "FILLED": "fontlabapp.fontui.ttext_model",
    "FlyDialog": "fontlabapp.fontui.fly_windows",
    "FlyPage": "fontlabapp.fontui.fly_page",
    "FlyPalette": "fontlabapp.fontui.fly_windows",
    "FlyWidget": "fontlabapp.fontui.fly",
    "GlyphInput": "fontlabapp.fontui.fly_page",
    "Line": "fontlabapp.fontui.ttext_model",
    "MasterInput": "fontlabapp.fontui.fly_page",
    "SPACING": "fontlabapp.fontui.ttext_model",
    "TText": "fontlabapp.fontui.ttext",
    "TextStyle": "fontlabapp.fontui.ttext_model",
    "OwnedWidget": "fontlabapp.qt.widgets",
    "compact": "fontlabapp.qt.compact",
    "host_fly": "fontlabapp.fontui.hosting",
    "open_fly": "fontlabapp.fontui.hosting",
    "compact_dialog": "fontlabapp.qt.compact",
    "compact_layout": "fontlabapp.qt.compact",
    "controls_box": "fontlabapp.qt.compact",
    "frameless": "fontlabapp.qt.compact",
    "split_view": "fontlabapp.qt.compact",
    "create_dialog": "fontlabapp.qt.widgets",
    "create_panel": "fontlabapp.qt.widgets",
    "create_widget": "fontlabapp.qt.widgets",
    "escape_help": "fontlabapp.qt.help",
    "missing_help": "fontlabapp.qt.help",
    "polish": "fontlabapp.qt.polish",
    "set_primary": "fontlabapp.qt.polish",
    "set_help": "fontlabapp.qt.help",
}


def __getattr__(name: str) -> Any:
    """Resolve one original public object only when it is requested."""
    try:
        source = _EXPORTS[name]
    except KeyError as error:
        raise AttributeError(name) from error
    # Not kept here: after a reload of the source module, a kept class would be the old one.
    return getattr(import_module(source), name)


def __dir__() -> list[str]:
    """List only the names published by this facade."""
    return sorted(__all__)
