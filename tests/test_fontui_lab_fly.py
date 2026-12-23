# this_file: tests/test_fontui_lab_fly.py
"""The Font UI Lab tools in the Fly layout, on real Qt."""

import importlib
import sys
from types import SimpleNamespace as NS

import pytest
from _hosting_fake import fresh_modules
from _studio_qt import QtCore, gui_namespace
from ufoLib2 import Font

from fontlabapp.qt.help import missing_help

PREFIXES = (
    "fontlabapp.fontui.",
    "fontlabapp.studios.",
    "fontlabapp.glyphs.names.ui",
    "fontlabapp.proof.reports.",
    "fontlabapp.proof.extrema.ui",
    "fontlabapp.features.categories.ui",
)


def lab_font():
    font = Font()
    font.info.unitsPerEm, font.info.ascender, font.info.descender = 1000, 800, -200
    for name, code, width in (("A", 65, 600), ("V", 86, 620)):
        glyph = font.newGlyph(name)
        glyph.unicodes, glyph.width = [code], width
        pen = glyph.getPen()
        pen.moveTo((50, 0))
        pen.lineTo((300, 700))
        pen.lineTo((550, 0))
        pen.closePath()
    font.glyphOrder = ["A", "V"]
    font["A"].appendAnchor({"name": "top", "x": 300, "y": 700})
    return font


@pytest.fixture
def lab(monkeypatch):
    """``show(module, font)`` opens a tool; every tool is released at the end."""
    gui = gui_namespace()

    class Line(gui.QLineEdit):  # PythonQt has the text as a property
        text = property(gui.QLineEdit.text)

    class Dialog(gui.QDialog):
        palette = property(gui.QDialog.palette)

    gui.QDialog = Dialog
    qt = NS(QtCore=QtCore, QtGui=gui)
    monkeypatch.setitem(sys.modules, "PythonQt", qt)
    parent = gui.QWidget()
    owners = []

    def show(name, *args):
        module = importlib.import_module(f"fontlabapp.fontui.{name}")
        owner = module.show(*args, parent)
        owners.append(owner)
        # A preview that the shared one replaces goes on the next event.
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        return owner

    with fresh_modules(PREFIXES):
        # Only the pair editor reads ``.text`` directly; the help check needs the Qt class.
        view = importlib.import_module("fontlabapp.fontui.kerning_view")
        view.QtGui = NS(**{**vars(gui), "QLineEdit": Line})
        yield NS(show=show, qt=qt)
        for owner in owners:
            if not owner.release():  # some tools release on the next event
                QtCore.QCoreApplication.processEvents()
                assert owner.release()
        parent.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def live_font(font):
    """The same font as FontLab serves it: with a backend and an identity."""
    from fontlab_fontport.live import RFont
    from fontlab_fontport.memory import UFOBackend

    return RFont(UFOBackend(font))


def native_font(font, monkeypatch):
    """A font that passes the check for an open FontLab font."""
    from fontlab_fontport.live import RFont
    from fontlab_fontport.memory import UFOBackend

    class Backend(UFOBackend):
        font_id = 7

        def __init__(self, font_id, owns_document=False):
            super().__init__(font)

        def _package(self):
            return NS(id=1, fgId=7)

    sequence = importlib.import_module("fontlabapp.fontui.sequence")
    monkeypatch.setattr(sequence, "NativeFontBackend", Backend)
    return RFont(Backend(7))


def assert_gone(*owners):
    """After the window is deleted nothing listens to FontLab for it any more."""
    for _ in range(3):  # some tools release on the next event
        QtCore.QCoreApplication.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    for owner in owners:
        assert owner.closed and not owner.connections and owner._close_complete, owner


def world(font):
    return NS(AllFonts=lambda: [font], refresh=lambda: [font])


#: module, areas, the blue button, and whether it takes a FontWorld.
TOOLS = [
    ("anchor_components", ["inputs", "process"], "refresh_button", False),
    ("glyph_metrics", ["inputs", "process"], "refresh_button", False),
    ("node_counts_masters", ["inputs", "process"], "refresh_button", False),
    ("master_compatibility", ["inputs", "process"], "refresh_button", False),
    ("unicode_order", ["inputs", "process"], "refresh_button", False),
    ("kerning_proof", ["inputs", "process"], None, False),
    ("kerning_groups", ["inputs", "process"], None, False),
    ("feature_proof", ["process"], None, False),
    ("master_width_comparison", ["process"], "refresh_button", False),
    ("batch_recipes", ["inputs", "process"], None, None),
    ("detached_transform", ["inputs", "process"], None, False),
    ("tabular_audit", ["inputs", "process"], "refresh_button", True),
    ("open_fonts_overview", ["inputs", "process"], "refresh_button", True),
]


@pytest.mark.parametrize("name,areas,primary,by_world", TOOLS)
def test_tool_when_shown_then_fly_areas_help_and_one_blue_button(
    lab, monkeypatch, name, areas, primary, by_world
):
    font = lab_font()
    if name == "detached_transform":
        font = live_font(font)
    if name == "master_width_comparison":
        font = native_font(font, monkeypatch)
    args = [] if by_world is None else [world(font) if by_world else font]
    tool = lab.show(name, *args)
    window = tool.owned.widget
    assert sorted(tool.page.areas) == areas
    assert missing_help(window) == []
    blue = [b for b in window.findChildren(lab.qt.QtGui.QPushButton) if b.isDefault()]
    main = {
        "kerning_proof": lambda: [tool.editor.apply_button],
        "feature_proof": lambda: [tool.editor.apply_button],
        "batch_recipes": lambda: [tool.panel.start_button],
        "detached_transform": lambda: [tool.capture_button],
        "kerning_groups": lambda: [tool.groups.buttons["add_members"]],
    }.get(name, lambda: [getattr(tool.fly, primary)])
    assert blue == main(), [b.text() for b in blue]
    inside = tool.page.widget.findChildren(lab.qt.QtGui.QPushButton)
    assert not [b for b in inside if b.text().startswith(("Refresh", "Apply", "Close"))]
    owned = [o for o in (tool.fly, tool.fly.bar, tool.fly.preview) if o is not None]
    tool.fly.close_button.click()  # Close goes through the dialog
    assert not window.isVisible()
    assert_gone(*owned)


# master_compatibility clears the preview for a font that is not open in FontLab.
@pytest.mark.parametrize(
    "name", ["anchor_components", "glyph_metrics", "node_counts_masters"]
)
def test_glyph_list_when_a_glyph_is_chosen_then_the_preview_shows_it(lab, name):
    tool = lab.show(name, lab_font())
    tool.browser.glyph_list.setCurrentRow(1)
    assert tool.fly.preview is tool.browser.preview
    assert tool.fly.preview.name == "V" and tool.fly.preview.model.data is not None
    assert tool.fly.preview.style.anchors  # the anchors stay visible, as before
    tool.browser.filter("nothing")
    assert tool.fly.preview.name is None


def test_font_list_when_a_font_is_chosen_then_its_glyphs_can_be_previewed(lab):
    tool = lab.show("tabular_audit", world(lab_font()))
    tool.browser.font_list.setCurrentRow(-1)
    tool.browser.font_list.setCurrentRow(0)
    tool.browser.browser.glyph_list.setCurrentRow(1)
    preview = tool.fly.preview
    assert preview.name == "V" and preview.model.data is not None, preview.model.status


def test_glyph_pane_when_the_font_changes_then_the_layer_follows(lab):
    pane = importlib.import_module("fontlabapp.fontui.hosting").GlyphPane(None)
    assert pane.model.layer == "public.default"
    pane.font = NS(defaultLayerName="Regular")  # as the masters of FontLab
    pane.set_glyph(None)
    assert pane.model.layer == "Regular"
    pane.font = None
    pane.set_glyph(None)
    pane.close()


class Host:
    """The main window that ``show_script_dialog`` asks for."""

    def __init__(self, qt):
        self.window = qt.QtGui.QMainWindow()

    def MainWindow(self):
        return self.window


def graph_capture(**kwargs):
    from fontlabapp.components.graph.elastic.physics import Graph

    return Graph.from_rows((("A", ()), ("Aacute", ("A",))))


@pytest.mark.parametrize(
    "module,opener,blue",
    [
        ("components.graph.model", "show", "Refresh"),
        ("components.graph.model", "show_official", "Refresh"),
        ("qt.find_files.model", "show", "Find"),
        ("qt.find_files.model", "show_bytes", "Find"),
        ("qt.images.viewer.model", "show", "Open…"),
        ("qt.images.viewer.model", "show_bounded", "Open…"),
        ("proof.extrema.model", "show_all", "Run"),
        ("contours.svg_path.model", "show", "Refresh"),
        ("masters.node_report.model", "show", "Refresh"),
    ],
)
def test_tool_window_when_shown_then_fly_page_help_and_one_blue_button(
    lab, monkeypatch, module, opener, blue
):
    monkeypatch.setitem(sys.modules, "fontlab", Host(lab.qt))
    monkeypatch.setattr(sys, "_fontlab_samples", {}, raising=False)
    native = importlib.import_module("fontlabapp.components.graph.native")
    monkeypatch.setattr(native, "capture", graph_capture)
    window = getattr(importlib.import_module("fontlabapp." + module), opener)()
    try:
        assert missing_help(window) == []
        buttons = window.findChildren(lab.qt.QtGui.QPushButton)
        assert [b.text() for b in buttons if b.isDefault()] == [blue]
        shown = [b.text() for b in buttons if b.isVisible()]
        assert shown.count("Close") == 1 and shown.count("Refresh") <= 1
        assert not [m for m in window.findChildren(lab.qt.QtGui.QMenuBar) if m.isVisible()]
        assert not window.last_error if hasattr(window, "last_error") else True
    finally:
        fly = window.fly
        fly.close_button.click()
    assert not window.isVisible() and not sys._fontlab_samples
    assert_gone(fly)


@pytest.mark.parametrize(
    "name,areas",
    [
        ("source_comparison", ["inputs", "process"]),
        ("representation_notifications", ["inputs", "process"]),
        ("interpolation_preview", ["inputs", "process"]),
    ],
)
def test_owned_tool_when_shown_then_fly_page_help_and_one_blue_button(lab, name, areas):
    font = live_font(lab_font()) if name == "source_comparison" else lab_font()
    parent = lab.qt.QtGui.QWidget()
    parent.show()
    module = importlib.import_module("fontlabapp.fontui." + name)
    tool = module.show(font, parent)
    window, fly = tool.widget, tool.fly
    assert sorted(tool.page.areas) == areas and tool.status is fly.status
    assert missing_help(window) == []
    buttons = window.findChildren(lab.qt.QtGui.QPushButton)
    assert [b.text() for b in buttons if b.isDefault()] == ["Refresh"]
    shown = [b.text() for b in buttons if b.isVisible()]
    assert shown.count("Close") == 1 and shown.count("Refresh") == 1
    if name == "source_comparison":
        glyph = tool.glyph.itemText(tool.glyph.count() - 1)
        tool.glyph.setCurrentIndex(tool.glyph.count() - 1)
        assert fly.preview.name == glyph
    fly.close_button.click()
    parent.deleteLater()
    assert_gone(fly, tool)
    assert tool not in module._HANDLES


def test_selection_panel_when_shown_then_one_page_and_both_texts_in_the_status(
    lab, monkeypatch
):
    monkeypatch.setitem(sys.modules, "fontlab", Host(lab.qt))
    monkeypatch.setattr(sys, "_fontlab_samples", {}, raising=False)
    panels = importlib.import_module("fontlabapp.contours.selection.panel.model")
    base = importlib.import_module("fontlabapp.contours.selection.panel.ui")
    monkeypatch.setattr(base.scripting, "current_package", lambda *args: None)

    class Panel(panels.panel_type()):
        TITLE, KEY, ACTION = "Remover", "remover", "Remove"
        SCOPE, CONSENT, ready = False, "", False

        def plan(self):
            if not self.ready:
                raise ValueError("Select nodes first.")
            return [NS(note="")]

        def cells(self, row):
            return ["a · Light", "Will remove 1 item"]

    window = panels.show(Panel, "remover")
    fly = window.fly
    assert fly.preview is None
    assert missing_help(window) == []
    assert fly.status.text() == "Select nodes first."
    assert window.apply_button.isDefault() and not window.apply_button.isEnabled()
    shown = [b.text() for b in window.findChildren(lab.qt.QtGui.QPushButton) if b.isVisible()]
    assert sorted(shown) == ["Close", "Remove", "Use selection"]
    window.ready = True
    window.refresh()
    assert fly.status.text() == "1 row ready" and window.apply_button.isEnabled()
    again = panels.show(Panel, "remover")  # the registry replaces the old window
    assert again is not window and not window.isVisible()
    assert_gone(fly)
    window, fly = again, again.fly
    fly.close_button.click()
    assert not window.isVisible() and not sys._fontlab_samples
    assert_gone(fly)


def test_tool_when_the_window_is_closed_then_its_layout_closes_too(lab):
    tool = lab.show("glyph_metrics", lab_font())
    fly, bar, preview = tool.fly, tool.fly.bar, tool.fly.preview
    tool.owned.widget.close()
    assert_gone(fly, bar, preview)


def test_image_window_when_a_command_changes_then_its_button_follows(
    lab, monkeypatch, tmp_path
):
    monkeypatch.setitem(sys.modules, "fontlab", Host(lab.qt))
    monkeypatch.setattr(sys, "_fontlab_samples", {}, raising=False)
    from fontlabapp.qt.images.viewer import model

    picture = lab.qt.QtGui.QImage(40, 30, lab.qt.QtGui.QImage.Format_RGB32)
    assert picture.save(str(tmp_path / "a.png"))
    window = model.show_bounded()
    zoom, fit = window.command_buttons["zoom_in"], window.command_buttons["fit"]
    assert not zoom.isEnabled() and not fit.isEnabled()
    assert window.load(str(tmp_path / "a.png"))
    assert zoom.isEnabled()
    zoom.click()
    assert window.scale == 1.25
    fit.click()
    assert window.fit and fit.isChecked() and not zoom.isEnabled()
    window.close()


def test_kerning_groups_when_the_tab_changes_then_each_tab_has_its_own_status(lab):
    tool = lab.show("kerning_groups", lab_font())
    tabs, status = tool.fly.tabs, tool.fly.status
    assert "group" in status.text()
    tabs.setCurrentIndex(1)
    assert "pair" in status.text()
    tool.groups.diagnostic.setText("Said by the first tab")
    assert "pair" in status.text()
    tabs.setCurrentIndex(0)
    assert status.text() == "Said by the first tab"


def test_category_report_when_shown_then_fly_page_and_credits(lab, monkeypatch):
    monkeypatch.setitem(sys.modules, "fontlab", Host(lab.qt))
    monkeypatch.setattr(sys, "_fontlab_samples", {}, raising=False)
    from fontlabapp.features.categories import model

    window = model.show(lambda *args: ("Letter", None))
    fly = window.fly
    assert missing_help(window) == [] and window.refresh_button.isDefault()
    labels = fly.about_box.findChildren(lab.qt.QtGui.QLabel)
    assert any("Simon Cozens" in label.text() for label in labels)
    window.close()
    assert_gone(fly)
