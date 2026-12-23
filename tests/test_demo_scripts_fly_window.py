# this_file: tests/test_demo_scripts_fly_window.py
"""Offline run of examples/demos/Widgets/Fly Window Demo.py on real Qt (PySide6).

With a font the window has its preview and the parts page; without one it says so.
Offline results are not native FontLab acceptance.
"""

import importlib
import sys
from types import SimpleNamespace as NS

import pytest

pytest.importorskip("PySide6.QtWidgets")

from _demo_support import run_script, script_path
from _studio_qt import QtCore, gui_namespace
from _tmetrics_fakes import EditableFont

import fontlabapp.core.scripting as scripting

DEMO = script_path("Widgets", "Fly Window Demo")
PREFIX = "fontlabapp.fontui."


@pytest.fixture
def fontui(monkeypatch):
    """Fontui modules bound to real Qt for this test; the earlier ones come back."""
    saved = {n: m for n, m in sys.modules.items() if n.startswith(PREFIX)}
    for name in saved:
        del sys.modules[name]
    monkeypatch.setitem(
        sys.modules, "PythonQt", NS(QtCore=QtCore, QtGui=gui_namespace())
    )
    yield importlib.import_module("fontlabapp.fontui.tmetrics")
    for name in [n for n in sys.modules if n.startswith(PREFIX)]:
        del sys.modules[name]
    sys.modules.update(saved)
    for name, module in saved.items():
        parent, _, leaf = name.rpartition(".")
        setattr(sys.modules[parent], leaf, module)


@pytest.mark.parametrize("has_font", [True, False], ids=["font", "no-font"])
def test_fly_window_demo_when_run_then_shows_parts_or_no_font(
    fontui, monkeypatch, has_font
) -> None:
    package = NS(id=1, masters=["Regular"], defaultMaster="Regular")
    monkeypatch.setattr(
        scripting, "current_package", lambda: package if has_font else None
    )
    monkeypatch.setattr(fontui, "_current_font", EditableFont)

    names = run_script(DEMO)

    (palette,) = names["_KEEP"]
    window = palette.fly
    try:
        assert window.widget.windowTitle() == "Fly Window Demo"
        assert not window.widget.isHidden()
        title = window.tabs.tabText(0)
        if has_font:
            assert title == "Parts" and type(window.preview).__name__ == "TText"
            assert window.preview.read_only and window.bar is not None
        else:
            assert title == "No font" and window.preview is None
            assert "font" in window.status.text().lower()
    finally:
        palette.close()


def test_fly_window_demo_when_imported_then_nothing_runs() -> None:
    names = run_script(DEMO, run_name="imported")
    assert names["_KEEP"] == [] and callable(names["main"])
