# this_file: tests/test_fontui_window_fly.py
"""The single windows of ``_window_layouts`` in the Fly layout, on real Qt."""

import importlib
import sys
from types import SimpleNamespace as NS

import pytest
from PySide6 import QtCore
from test_fontui_lab_fly import Host, assert_gone, lab_font, live_font
from test_fontui_lab_fly import lab as _lab

from fontlabapp.qt.help import missing_help

lab = _lab


class Items(QtCore.QObject):
    """The signals of FontLab's change queue."""

    historyChanged = QtCore.Signal()
    historyIndexChanged = QtCore.Signal(int)
    glyphUpdated = QtCore.Signal(int, int)
    glyphsUpdated = QtCore.Signal(int, object)
    signalPackageClosed = QtCore.Signal(object)


@pytest.fixture
def host(lab, monkeypatch):
    """``lab`` with a main window, its own window registry and a current font."""
    main, items = Host(lab.qt), Items()
    main.flItems = NS(instance=lambda: NS(qobject=items))
    monkeypatch.setitem(sys.modules, "fontlab", main)
    monkeypatch.setattr(sys, "_fontlab_samples", {}, raising=False)
    lab.font = live_font(lab_font())
    tmetrics = importlib.import_module("fontlabapp.fontui.tmetrics")
    monkeypatch.setattr(tmetrics, "_current_font", lambda: lab.font)
    return lab


def visible(window, qt):
    """The buttons on screen, in reading order."""
    found = [b for b in window.findChildren(qt.QtGui.QPushButton) if b.isVisible()]
    corner = qt.QtCore.QPoint(0, 0)
    return sorted(
        found, key=lambda b: (b.mapTo(window, corner).y(), b.mapTo(window, corner).x())
    )


def check(window, fly, qt, blue, areas):
    assert "; ".join(missing_help(window)) == ""
    buttons = visible(window, qt)
    assert [b.text() for b in buttons if b.isDefault()] == ([blue] if blue else [])
    page = next(iter(fly._pages.values()))
    assert sorted(page.areas) == areas
    inside = [b.text() for b in visible(page.widget, qt)]
    assert not [t for t in inside if t.startswith(("Refresh", "Apply", "Close"))], inside


@pytest.fixture
def owned(host):
    """``open(module, opener, *args)`` for tools that own their window."""
    parent = host.qt.QtGui.QWidget()
    parent.show()
    owners = []

    def open_(module, opener, *args):
        found = importlib.import_module("fontlabapp.fontui." + module)
        owner = getattr(found, opener)(*args, parent=parent)
        owners.append(owner)
        return owner

    yield open_
    for owner in owners:
        owner.close()
    parent.deleteLater()


def test_roundtrip_when_shown_then_report_page_and_inspect_is_the_main_button(host, owned):
    owner = owned("ufo_roundtrip", "show", host.font)
    check(owner.widget, owner.fly, host.qt, "Inspect", ["process"])
    owner.inspect_button.click()
    assert "source_to_imported" in owner.text.toPlainText()
    assert owner.status is owner.fly.status and "complete" in owner.status.text()
    owner.fly.close_button.click()
    assert_gone(owner, owner.fly)


def test_glyph_editor_when_shown_then_canvas_is_the_preview_and_edits_still_write(host, owned):
    owner = owned("tglyph", "show_tglyph", host.font, "A")
    fly = owner.fly
    check(owner.widget, fly, host.qt, None, ["process"])
    assert owner.widget.windowTitle() == "TGlyph" and not owner.read_only
    top, bottom = fly.splitter.sizes()
    assert top > 3 * bottom, "the glyph gets the window"
    owner.model.selection = {(0, 0)}
    before = owner.model.data.contours[0].points[0].x
    owner.key_press(host.qt.QtCore.Qt.Key_Right)
    assert owner.model.data.contours[0].points[0].x == before + 1
    assert "A on public.default" in fly.status.text()
    owner.next_control.click()
    assert owner.model.name == "V" and owner.name_control.text() == "V"
    owner.layer_control.setCurrentIndex(0)
    bar = fly.bar
    fly.close_button.click()
    assert_gone(owner, fly, bar)


def test_character_map_when_characters_change_then_preview_and_report_follow(host, monkeypatch):
    from fontlabapp.glyphs.character_map import capture, model

    facts = model.Snapshot((7, 70, "Regular"), (model.Glyph(1, "A", (65,)),))
    monkeypatch.setattr(capture, "capture", lambda: facts)
    for opener in (model.show, model.show_official):
        window = opener()
        fly = window.fly
        check(window, fly, host.qt, "Copy Text", ["inputs", "process"])
        window.text.setText("A/V")
        assert [cell.name for cell in fly.preview.cells][::2] == ["A", "V"]
        assert window.text.text() == "A/V", "the preview does not write back"
        assert "2: U+002F → MISSING" in window.output.toPlainText()
        assert not fly.bar.field.isVisible() and window.text.isVisible()
        host.font = live_font(lab_font())
        window.refresh_button.click()
        assert fly.preview.font is host.font
        view = fly.preview
        fly.close_button.click()
        assert not window.isVisible() and not sys._fontlab_samples
        assert_gone(fly, view)


def test_character_map_when_no_font_then_no_preview_and_the_text_field_stays(host, monkeypatch):
    from fontlabapp.glyphs.character_map import capture, model

    def refuse():
        raise ValueError("Open a font first.")

    monkeypatch.setattr(capture, "capture", refuse)
    host.font = None
    window = model.show()
    assert window.fly.preview is None and window.text.isVisible()
    assert window.fly.status.text() == "Open a font first."
    window.close()


def test_sidebearing_marker_when_shown_then_small_window_without_a_blue_button(
    host, monkeypatch
):
    ui = importlib.import_module("fontlabapp.metrics.canvas_rsb.ui")
    monkeypatch.setattr(ui, "current_package", lambda: None)
    monkeypatch.setattr(ui, "FontLab", lambda: None)
    from fontlabapp.metrics.canvas_rsb import model

    window = model.show()
    check(window, window.fly, host.qt, None, ["process"])
    assert window.fly.opens_big() is False
    assert "Open a font" in window.fly.status.text()
    assert model.show() is not window, "the registry replaces the old window"
    assert_gone(window.fly)
    sys._fontlab_samples[ui.KEY].close()


def test_copy_layers_when_a_glyph_is_clicked_then_only_the_preview_changes(host, monkeypatch):
    from fontlabapp.core import edit_guards, scripting
    from fontlabapp.fontui.teaching_writers import copy_layers_from_font as tool

    chosen = [["A", "V"]]
    package = NS(id=1, fgId=5, master="public.default")
    monkeypatch.setattr(scripting, "current_package", lambda *args: package)
    monkeypatch.setattr(scripting, "names_font_window_selection", lambda **kw: chosen[0])
    monkeypatch.setattr(edit_guards, "require_selection_window", lambda key: None)
    monkeypatch.setattr(tool, "registered_fonts", lambda: {5: ("Own", None), 6: ("Other", None)})
    tool.main()
    window = sys._fontlab_samples[tool.KEY]
    fly = window.fly
    check(window, fly, host.qt, "Copy", ["inputs", "process"])
    assert fly.preview.name == "A" and window.source_picker.itemText(0) == "Other [6]"
    names = next(
        v for v in window.findChildren(host.qt.QtGui.QListWidget) if v.count() == 2
    )
    plan = window.plan_data = {"rows": []}
    names.setCurrentRow(1)
    assert fly.preview.name == "V" and window.plan_data is plan
    window.suffix_field.setText(".new")
    assert window.plan_data is None, "a setting makes the plan stale, as before"
    window.action_buttons[3].click()
    assert "Preview first" in fly.status.text()
    chosen[0] = ["V"]
    window.action_buttons[0].click()
    assert names.count() == 1 and fly.preview.name == "V"
    fly.close_button.click()
    assert_gone(fly)


def holder(tmp_path):
    from fontlabapp.proof.text_holder import model

    return model.show(path=tmp_path / "text.txt")


def test_text_holder_when_no_size_is_saved_then_fly_fits_it(host, tmp_path):
    window = holder(tmp_path)
    fly = window.fly
    check(window, fly, host.qt, None, ["process"])
    shown = [b.text() for b in visible(window, host.qt)]
    assert shown == ["Find", "Replace", "Save", "Save && Close", "Ignore && Close"]
    assert not [b for b in visible(window, host.qt) if b.autoDefault()], "Return is safe"
    window.editor.setPlainText("kept")
    window.save_button.click()
    assert fly.status.text() == "Content saved."
    window.editor.setPlainText("dropped")
    fly.close_button.click()
    assert_gone(fly)
    again = holder(tmp_path)
    assert again.editor.toPlainText() == "kept"
    again.close()


def test_text_holder_when_the_user_sized_it_then_the_size_returns(host, tmp_path):
    window = holder(tmp_path)
    window.resize(640, 520)
    window.close()
    again = holder(tmp_path)
    assert (again.width(), again.height()) == (640, 520)
    again.resize(700, 560)
    replaced = holder(tmp_path)  # an open window hands its size over
    assert replaced is not again
    assert (replaced.width(), replaced.height()) == (700, 560)
    replaced.close()


def test_font_info_when_shown_then_form_report_and_bar(host, owned):
    owner = owned("font_info_metrics", "show", host.font)
    check(owner.widget, owner.fly, host.qt, "Apply", ["process"])
    assert owner.fly.big and owner.diagnostic is owner.fly.status
    assert set(owner.fields) == set(
        importlib.import_module("fontlabapp.fontui._window_layouts")._INFO
    )
