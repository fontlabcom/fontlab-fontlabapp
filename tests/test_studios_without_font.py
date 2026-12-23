# this_file: tests/test_studios_without_font.py
"""Every studio opens a window that says "open a font" when FontLab has no font.

One subprocess opens them all on offscreen Qt, so no fake module leaks into
other tests. The entries are the calls of the Scriptmix menu scripts.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
#: Reports that read the font only on Refresh.
ON_REFRESH = {"Font Revision Comparison", "Geometry Audit"}
#: Menu title: module, function, positional arguments, keyword arguments.
STUDIOS = {
    "Advance Widths": ("studios.advance_widths", "show", [], {}),
    "Align and Nudge": ("fontui", "outline_studio", ["Align and Nudge"], {}),
    "Anchor Studio": ("studios.anchor_studio", "show", [], {}),
    "Anchor Transfer": ("studios.anchor_transfer", "show", [], {}),
    "Background Tools": ("studios.background_tools", "show", [], {}),
    "Character Consistency": ("studios.character_consistency.app", "show", [], {}),
    "Component Audit": ("studios.component_audit", "show", [], {}),
    "Component Studio": ("studios.component_studio", "show", [], {}),
    "Contour Selection": ("fontui.contour_selection", "show", [], {}),
    "Curve Editor": ("fontui.outline_editing", "show", ["Curve Editor"], {}),
    "Derived Glyphs": ("studios.derived_glyphs.outline", "show", [], {}),
    "Encoding and Order": ("studios.encoding_order.app", "show", [], {}),
    "Feature Authoring": ("studios.feature_authoring.app", "show", [], {}),
    "Font Audit": ("studios.font_audit.practical", "show", [], {}),
    "Font Identity": ("studios.font_identity.app", "show", [], {}),
    "Font Revision Comparison": ("fontui.font_revision_comparison", "show", [], {}),
    "Geometry Audit": ("fontui.geometry_audit", "show", [], {}),
    "Glyph Identity": ("studios.glyph_identity.app", "show", [], {}),
    "Glyph Labels": ("studios.glyph_labels.app", "show", [], {}),
    "Guide Studio": ("studios.guide_studio", "show", [], {}),
    "Hint Tools": ("studios.hint_tools", "show", [], {}),
    "Interpolation Doctor": ("studios.interpolation_doctor", "show", [], {}),
    "Kerning Batch": ("studios.kerning_batch", "show", [], {"consolidated": True}),
    "Kerning Browser": ("studios.kerning_browser", "show", [], {"consolidated": True}),
    "Kerning Studio": ("studios.kerning_studio", "show", [], {"consolidated": True}),
    "Layer Manager": ("studios.layer_manager", "show", [], {}),
    "Mark Attachment": ("studios.mark_attachment", "show", [], {}),
    "Nastaliq Connections": ("studios.nastaliq_connections.app", "show", [], {}),
    "Node Editor": ("studios.node_editor", "show", [], {}),
    "Outline Compatibility": ("fontui", "show_outline_compatibility", [], {}),
    "Outline Doctor": ("fontui.outline_editing", "show", ["Outline Doctor"], {}),
    "Proof Studio": ("studios.proof_studio", "show", [], {}),
    "Shape Generators": ("studios.shape_generators.app", "show", [], {}),
    "Spacing Studio": ("studios.spacing_studio", "show", [], {}),
    "Transform Studio": ("fontui", "outline_studio", ["Transform Studio"], {}),
    "Vertical Metrics": (
        "studios.vertical_metrics.app",
        "show_vertical_metrics",
        [],
        {},
    ),
}


#: Studio packages without a menu script of their own.
OTHERS = {
    "align_nudge",
    "anchor_component_inspector",
    "core_pythonqt_labs",
    "feature_explorer",
    "glyph_browser",
    "kerning_proof",
    "outline_doctor",
    "transform_studio",
}


def _open_all() -> None:
    """Child process: open each studio and print what its window says."""
    from importlib import import_module
    from types import ModuleType
    from types import SimpleNamespace as NS
    from unittest.mock import MagicMock

    from _studio_qt import gui_namespace
    from PySide6 import QtCore, QtWidgets

    gui = gui_namespace()
    gui.QStringListModel = QtCore.QStringListModel
    workspace = NS(currentPackage=None, packages=list)
    natives = {
        "PythonQt": NS(QtCore=QtCore, QtGui=gui),
        "fontlab": NS(
            flWorkspace=NS(instance=lambda: workspace),
            CurrentFont=lambda: None,
            CurrentGlyph=lambda: None,
            AllFonts=list,
            MainWindow=lambda: None,
            flItems=MagicMock(),
        ),
        "FL": NS(fl=NS(font=None, glyph=None, count=0, Selected=lambda *a: False)),
        "fontgate": MagicMock(),
        "fontpr": MagicMock(),
    }
    for name, content in natives.items():
        module = ModuleType(name)
        module.__dict__.update(vars(content))
        sys.modules[name] = content if isinstance(content, MagicMock) else module

    def both(widget: type, name: str, kind: type) -> None:
        """A PythonQt property is a value; PySide6 code calls it: allow both."""
        value = type(kind.__name__, (kind,), {"__call__": lambda self: self})
        read = getattr(widget, name)
        setattr(widget, name, property(lambda self: value(read(self))))

    both(QtWidgets.QWidget, "palette", gui.QPalette)
    both(QtWidgets.QWidget, "font", gui.QFont)
    both(QtWidgets.QComboBox, "currentIndex", int)
    both(QtWidgets.QComboBox, "currentText", str)
    report = {}
    for title, (module, function, args, kwargs) in STUDIOS.items():
        try:
            shell = getattr(import_module("fontlabapp." + module), function)(
                *args, **kwargs
            )
            labels = shell.widget.findChildren(QtWidgets.QLabel)
            if title in ON_REFRESH:
                shell.refresh_button.click()
            report[title] = {
                "visible": shell.widget.isVisible(),
                "title": shell.widget.windowTitle(),
                "text": " ".join(x.text() for x in labels if x.isVisibleTo(shell.widget)),
                "apply": shell.apply_button.isVisible() and shell.apply_button.isEnabled(),
            }
            shell.close()
        except BaseException as error:  # noqa: BLE001 - the parent reports it by studio
            import traceback

            report[title] = {"error": repr(error), "trace": traceback.format_exc()[-600:]}
    print("REPORT" + json.dumps(report), flush=True)
    os._exit(0)


@pytest.fixture(scope="module")
def report():
    paths = [str(ROOT / "src"), str(ROOT / "tests"), os.environ.get("PYTHONPATH", "")]
    done = subprocess.run(
        [sys.executable, "-B", __file__],
        env={
            **os.environ,
            "QT_QPA_PLATFORM": "offscreen",
            "PYTHONPATH": os.pathsep.join(paths),
        },
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    lines = [x for x in done.stdout.splitlines() if x.startswith("REPORT")]
    assert lines, done.stderr[-3000:]
    return json.loads(lines[0].removeprefix("REPORT"))


@pytest.mark.parametrize("title", STUDIOS)
def test_studio_when_no_font_then_window_with_message(report, title):
    found = report[title]
    assert "error" not in found, found
    assert found["visible"] and found["title"]
    assert re.search("open a (current reference )?font", found["text"].lower()), found
    assert not found["apply"]


def test_studios_when_added_then_listed_here():
    packages = {p.parent.name for p in (ROOT / "src/fontlabapp/studios").glob("*/__init__.py")}
    listed = {m.split(".")[1] for m, *_ in STUDIOS.values() if m.startswith("studios.")}
    assert packages - OTHERS == listed


if __name__ == "__main__":
    _open_all()
