# this_file: tests/test_kerning_batch_help.py
"""Kerning Batch opens on its first pair and routes each action to its own table."""

import pytest
from _studio_qt import assert_tabs_fit, isolated_studio_modules, studio_qt  # noqa: F401
from test_studio_kerning_tools import FONT, labels, native_host, package  # noqa: F401


@pytest.mark.usefixtures("isolated_studio_modules", "native_host")
@pytest.mark.parametrize("consolidated", [False, True])
def test_batch_when_opened_then_help_on_every_tab_and_selected_pair(
    studio_qt, consolidated
):
    from PythonQt import QtGui
    from fontlabapp.core import scripting
    from fontlabapp.qt.help import missing_help
    from fontlabapp.studios.kerning_batch import show

    class Preview(QtGui.QWidget):
        def set_text(self, text):
            self.text = text

        def set_layer(self, layer):
            self.layer = layer

        def highlight_pair(self, left, right):
            self.marked = left, right

    pkg = package()
    fl = scripting._native("FL").fl
    fl.font = [pkg.findName("A"), pkg.findName("period"), pkg.findName("V")]
    fl.Selected = lambda index: index < 2
    shell = show(
        package=lambda: pkg,
        font=lambda: FONT,
        preview=lambda *_: Preview(),
        consolidated=consolidated,
    )
    studio_qt.owned.append(shell)
    assert_tabs_fit(shell)
    assert "Your settings stay the same" in shell.refresh_button.statusTip()
    assert shell.preview.text == "/A/V" and shell.preview.layer == "Regular"
    first = shell.kerning_tool.views[0].__self__
    assert first.grid.current_row() is first.grid.rows[0]
    assert shell.status.text() == first.count.text() == "4 pairs change (Regular 4)"
    assert shell.tabs.count() == 5 and shell.about.text()
    masters, alone = ["inputs", "process"], ["process"]
    areas = (
        [masters, masters, masters, alone, masters]
        if consolidated
        else [masters, masters, alone, masters, masters]
    )
    actions = {view.__self__.ACTION for view in shell.kerning_tool.views}
    for index in range(shell.tabs.count()):
        shell.tabs.setCurrentIndex(index)
        assert missing_help(shell.widget) == []
        assert sorted(shell._current_page().areas) == areas[index]
        assert not any(
            button.text() in ({"Refresh", "Apply"} | actions)
            for button in shell.tabs.findChildren(QtGui.QPushButton)
        )
        assert shell.refresh_button.isVisible() and shell.apply_button.isVisible()
    panels = [view.__self__ for view in shell.kerning_tool.views]
    copy = panels[4]
    shell.tabs.setCurrentWidget(copy.widget)
    assert not shell.apply_button.isEnabled()
    copy.targets.tick(["Bold"])
    assert shell.apply_button.isEnabled()
    if not consolidated:
        assert panels[5].names == ["A", "period"]
        shell.tabs.setCurrentIndex(0)
        selector = next(
            box
            for box in shell.tabs.currentWidget().findChildren(QtGui.QComboBox)
            if box.itemText(0) == "Round" and box.isVisible()
        )
        selector.setCurrentIndex(1)
        assert shell.apply_button.text() == "Scale"
        assert shell.apply_button.statusTip().startswith("**Scale**")
        assert not shell.apply_button.isEnabled()
        panels[1].parameter.setValue(50)
        assert shell.apply_button.isEnabled()
        shell.apply_button.click()
        assert labels(pkg) == ["Kerning Batch: Scale kerning on Regular"]
        assert pkg.values("Regular")[("A", "W")] == -22
        assert shell.status.text() == "Changed 4 pairs (Regular 4)"
        assert not selector.isVisible()  # each task has its own, and all agree
        selector.setCurrentIndex(0)
        assert selector.isVisible() and shell.apply_button.text() == "Round"


@pytest.fixture
def batch(studio_qt, native_host):
    from PythonQt import QtGui
    from fontlabapp.studios.kerning_batch import show

    class Preview(QtGui.QWidget):
        """What the panels need of ``TText``."""

        def set_lines(self, lines):
            self.lines = [(line.text, line.layer) for line in lines]

        def set_style(self, **changes):
            self.style = changes

        def set_text(self, text):
            self.lines = [(text, None)]

        def set_layer(self, layer):
            self.layer = layer

        def highlight_pair(self, left, right):
            self.marked = left, right

    def open_batch(pkg=None):
        pkg = pkg or package()
        view = Preview()
        shell = show(package=lambda: pkg, font=lambda: FONT, preview=lambda *_: view)
        Preview.has_bar = True  # from here on it is the shared preview
        studio_qt.owned.append(shell)
        panels = [view.__self__ for view in shell.kerning_tool.views]
        return shell, pkg, panels

    return open_batch


@pytest.mark.usefixtures("isolated_studio_modules")
def test_masters_when_none_ticked_then_refused_and_kept_after_refresh(batch):
    shell, pkg, (rounding, *_others) = batch()
    masters = rounding.master_input
    assert masters.names() == ["Regular"] and shell.apply_button.isEnabled()
    masters.tick([])
    assert rounding.edits == {} and rounding.grid.rows == []
    assert shell.status.text() == "Kerning Batch: Tick at least one master."
    assert not shell.apply_button.isEnabled() and not rounding.apply()
    shell.refresh_button.click()
    assert masters.names() == [] and not shell.apply_button.isEnabled()
    masters.tick(["Bold"])
    rounding.parameter.setValue(7)
    pkg.master = "Bold"
    shell.refresh_button.click()
    assert masters.names() == ["Bold"] == list(rounding.edits)
    shell.apply_button.click()
    assert labels(pkg) == ["Kerning Batch: Round kerning on Bold"]


@pytest.mark.usefixtures("isolated_studio_modules")
def test_masters_when_untouched_then_follow_the_current_master_of_the_font(batch):
    shell, pkg, (rounding, *_others) = batch()
    pkg.master = "Bold"
    shell.refresh_button.click()
    assert rounding.master_input.names() == ["Bold"] == list(rounding.edits)


@pytest.mark.usefixtures("isolated_studio_modules")
def test_preview_when_row_master_or_tab_changes_then_pair_in_context(batch):
    shell, _, panels = batch()
    view = shell.preview
    rounding, copy = panels[0], panels[4]
    rounding.grid.select("A  W", "Regular")
    text = view.lines[0][0]
    assert "/A/W" in text and view.lines == [(text, "Regular")]
    assert view.marked == ("A", "W")
    rounding.master_input.set_current("Bold")
    assert view.lines == [(text, "Bold")], "a click on a master shows the pair there"
    rounding.parameter.setValue(7)
    assert rounding.grid.current_row().glyph_name == "A  W", "the chosen row stays"
    shell.tabs.setCurrentWidget(copy.widget)
    assert [layer for _, layer in view.lines] == ["Regular"]
    copy.targets.tick(["Bold"])
    assert [layer for _, layer in view.lines] == ["Regular", "Bold"]
    assert shell.status.text() == copy.count.text()


@pytest.mark.usefixtures("isolated_studio_modules")
def test_punctuation_when_names_typed_then_old_plan_disarmed_until_replanned(batch):
    shell, pkg, panels = batch()
    panel = panels[5]
    shell.tabs.setCurrentWidget(panel.widget)
    panel.tool.selected_names = lambda: ["period"]
    panel.reselect()
    assert shell.apply_button.isEnabled()
    panel.glyphs.field.textEdited.emit("")  # Qt sends it before textChanged
    panel.glyphs.field.setText("period period A")
    assert not panel.ready() and not shell.apply_button.isEnabled()
    assert panel.typing.isActive()
    panel.typing.stop()
    panel.refresh()
    assert panel.names == ["period", "A"] and shell.apply_button.isEnabled()
    panel.tool.selected_names = lambda: []
    panel.glyphs.button.click()
    assert panel.glyphs.names() == [] and not shell.apply_button.isEnabled()
    assert pkg.history == []


def test_context_when_scripts_differ_then_letters_only_where_they_help():
    from types import SimpleNamespace as NS

    from fontlabapp.studios._kerning import in_context

    codes = {"H": 72, "n": 110, "zero": 48, "A": 65, "o": 111, "period": 46, "one": 49}
    codes |= {"alef-hb": 0x5D0, "ka-deva": 0x915, "a": 97, "n.sc": None, "a.sc": None}
    font = {name: NS(unicodes=[code] if code else []) for name, code in codes.items()}
    assert in_context(font, "A", "o") == "/H/H/A/o/n/n"
    assert in_context(font, "period", "A") == "/H/H/period/A/H/H"
    assert in_context(font, "one", "one") == "/zero/zero/one/one/zero/zero"
    assert in_context(font, "a.sc", "period") == "/n.sc/n.sc/a.sc/period/n.sc/n.sc"
    assert in_context(font, "period", "period") == "/H/H/period/period/H/H"
    assert in_context(font, "alef-hb", "period") == "/alef-hb/period"
    assert in_context(font, "A", "ka-deva") == "/A/ka-deva"
    assert in_context({}, "A", "V") == "/A/V"
