# this_file: tests/test_studio_background_tools.py
"""Exercise the real footer and every Background Tools page in offscreen Qt."""

import sys
from importlib import import_module
from types import SimpleNamespace as NS

import pytest
from _studio_qt import isolated_studio_modules, studio_qt  # noqa: F401
from test_background_broadcast import font  # noqa: F401
from test_background_outline import host  # noqa: F401

from fontlabapp.core import scripting
from fontlabapp.masters.background import transform
from fontlabapp.qt.help import missing_help


@pytest.fixture(autouse=True)
def fresh_pages(monkeypatch):
    """Bind the page classes to this test's offscreen Owned base."""
    from fontlabapp import fontui, studios

    key = "fontlabapp.fontui.background_tools"
    monkeypatch.setitem(studios._REGISTRY, "Background Tools", [])
    monkeypatch.delitem(sys.modules, key, raising=False)
    monkeypatch.delitem(vars(fontui), "background_tools", raising=False)
    yield
    sys.modules.pop(key, None)
    vars(fontui).pop("background_tools", None)


@pytest.fixture
def open_tools(isolated_studio_modules, studio_qt):  # noqa: F811
    tools = import_module("fontlabapp.studios.background_tools")

    def launch(package):
        shell = tools.show(package=package)
        studio_qt.owned.append(shell)
        return shell

    return launch


def test_open_and_reopen_without_font_explains_every_tab(open_tools):
    for _ in range(2):
        shell = open_tools(lambda: None)
        assert [shell.tabs.tabText(i) for i in range(shell.tabs.count())] == [
            "Copy to background",
            "Selection to all glyphs",
            "Transform",
        ]
        assert shell.about.text()
        for i in range(shell.tabs.count()):
            shell.tabs.setCurrentIndex(i)
            assert shell.widget.width() >= max(
                400, shell.widget.minimumSizeHint().width()
            )
            assert missing_help(shell.widget) == []
            assert not shell.apply_button.isEnabled()
            shell.refresh_button.click()
            assert shell.status.text() == "Open a font first."
        shell.show_about()
        assert missing_help(shell.widget) == []
        shell.about_box.hide()
        shell.close()


def test_copy_preview_and_apply_recheck_font(open_tools, host, monkeypatch):  # noqa: F811
    selection = []
    package = host.package
    monkeypatch.setattr(scripting, "names_selected_names", lambda: list(selection))
    shell = open_tools(lambda: package)
    assert "Select glyphs" in shell.status.text() and not shell.apply_button.isEnabled()
    selection.append("a")
    shell.refresh_button.click()
    page = shell.children[0]
    assert "a (Regular)" in page.output.toPlainText()
    assert shell.status.text() == "1 layer will change."
    assert "(s)" not in page.output.toPlainText()
    assert sorted(page.areas) == ["inputs", "process"]
    assert shell.preview_button.isHidden()  # Refresh reads again
    assert shell.apply_button.isEnabled()
    page.mode.setCurrentIndex(1)
    assert not shell.apply_button.isEnabled()
    shell.refresh_button.click()
    selection.append("b")
    shell.apply_button.click()
    assert "selection changed" in shell.status.text()
    selection.pop()
    shell.refresh_button.click()
    package = NS(id=99)
    shell.apply_button.click()
    assert "font changed" in shell.status.text()
    assert not shell.apply_button.isEnabled()
    package = host.package
    shell.refresh_button.click()
    shell.apply_button.click()
    assert "Copied 1 contour to 1 background in 1 glyph." in page.output.toPlainText()
    assert shell.status.text().startswith("Copied 1 contour")  # the result
    assert len(host.glyphs[0].findLayer("Regular").getMaskLayer(False).shapes) == 3


def test_selection_keeps_preview_only_for_wrong_window(open_tools, font, monkeypatch):  # noqa: F811
    glyphs, editor, changes = font
    monkeypatch.setattr(scripting, "names_selected_names", list)
    shell = open_tools(lambda: editor.occurrences[0].package)
    shell.tabs.setCurrentIndex(1)
    page = shell.children[1]
    assert "Regular" in page.output.toPlainText()
    assert shell.status.text() == "3 layers will change."
    shell.show_about()
    shell.about_box.hide()
    shell.tabs.setCurrentIndex(2)
    shell.tabs.setCurrentIndex(1)
    assert shell.status.text() == "3 layers will change."
    assert "1 selected contour" in page.output.toPlainText()
    assert "(s)" not in page.output.toPlainText()
    for control in (page.scope, shell.apply_button):
        help_text = control.statusTip().lower()
        assert "every editable glyph" in help_text
        assert "current master" in help_text and "all masters" in help_text
        assert "replaces existing backgrounds" in help_text
    shell.apply_button.click()
    assert shell.apply_button.isEnabled() and "Font window" in shell.status.text()
    assert not changes
    editor.context = (7, "Regular", "font", 13)
    page.scope.setCurrentIndex(1)
    assert "all masters" in page.output.toPlainText()
    shell.apply_button.click()
    assert len(changes) == 1 and not shell.apply_button.isEnabled()
    assert glyphs["a"].layers[1].getMaskLayer(False) is not None


def test_transform_requires_preview_after_each_change(open_tools, monkeypatch):
    monkeypatch.setattr(scripting, "names_selected_names", list)
    writes = []
    monkeypatch.setattr(
        transform,
        "preview",
        lambda action, text: NS(summary=lambda: action + text, targets=("a",)),
    )
    monkeypatch.setattr(
        transform, "apply", lambda plan: writes.append(plan.summary()) or "Changed."
    )
    shell = open_tools(lambda: NS(id=7))
    shell.tabs.setCurrentIndex(2)
    page = shell.children[2]
    page.amount.setText("105")
    assert not shell.apply_button.isEnabled()
    shell.refresh_button.click()
    assert page.output.toPlainText() == "Scale105"
    page.mode.setCurrentIndex(1)
    page.amount.setText("-10")
    shell.apply_button.click()
    assert not writes
    shell.refresh_button.click()
    shell.apply_button.click()
    assert writes == ["Shift-10"] and not shell.apply_button.isEnabled()


def test_selection_when_only_font_window_selected_then_one_instruction(
    open_tools, font, monkeypatch  # noqa: F811
):
    _, editor, _ = font
    editor.context = (7, "Regular", "font", 13)
    monkeypatch.setattr(scripting, "names_selected_names", list)
    shell = open_tools(lambda: editor.occurrences[0].package)
    shell.tabs.setCurrentIndex(1)
    assert (
        shell.status.text()
        == "Open a glyph in a Glyph window and select whole contours."
    )
    assert not shell.children[1].output.toPlainText()
    assert not shell.apply_button.isEnabled()


def test_copy_when_no_targets_then_reason_only_in_list(open_tools, host, monkeypatch):  # noqa: F811
    host.glyphs[0].findLayer("Regular").isLocked = True
    monkeypatch.setattr(scripting, "names_selected_names", lambda: ["a"])
    shell = open_tools(lambda: host.package)
    assert "locked" in shell.children[0].output.toPlainText()
    assert shell.status.text() == "Nothing to change."
    assert not shell.apply_button.isEnabled()
