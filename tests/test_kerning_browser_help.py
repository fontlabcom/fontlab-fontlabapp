# this_file: tests/test_kerning_browser_help.py
"""Cover all Kerning Browser tabs and switched views with an open font."""

import pytest
from _studio_qt import assert_tabs_fit, studio_qt, isolated_studio_modules  # noqa: F401
from test_studio_kerning_tools import FONT, native_host, package  # noqa: F401


@pytest.mark.parametrize("consolidated", [False, True])
def test_browser_when_switching_views_then_help_and_preview_follow_selection(
    studio_qt, isolated_studio_modules, native_host, consolidated
):
    from PythonQt import QtGui
    from fontlabapp.core import scripting
    from fontlabapp.qt.help import missing_help
    from fontlabapp.studios.kerning_browser import show

    pkg = package()
    fl = scripting._native("FL").fl
    fl.font = [pkg.findName("A"), pkg.findName("V"), pkg.findName("O")]
    fl.Selected = lambda index: index < 2
    preview = QtGui.QLabel()
    preview.set_text = preview.setText
    preview.set_layer = lambda master: None

    shell = show(
        package=lambda: pkg,
        font=lambda: FONT,
        preview=lambda *_: preview,
        consolidated=consolidated,
    )
    studio_qt.owned.append(shell)
    assert_tabs_fit(shell)
    assert "Your settings stay the same" in shell.refresh_button.statusTip()
    assert preview.text() == "/A/V"
    assert shell.tabs.count() == 5 and shell.about.text()
    choices = {"Pairs": ["Stored pairs", "Missing pairs"]}
    if consolidated:
        groups = next(
            view.__self__.groups
            for view in shell.kerning_tool.views
            if hasattr(view.__self__, "groups")
        )
        assert groups.glyph_field.text() == "A"
        assert groups.table.rows and groups.studio.preview is preview
        choices["Classes"] = ["All classes", "Shared classes"]
        choices["Masters"] = ["Compare masters", "VFJ limits"]
    for index in range(shell.tabs.count()):
        shell.tabs.setCurrentIndex(index)
        tab = shell.tabs.currentWidget()
        assert missing_help(shell.widget) == []
        names = choices.get(shell.tabs.tabText(index))
        if names or tab == shell.about:
            assert shell.preview_button.isHidden() and shell.apply_button.isHidden()
        if names:
            selector = next(
                box
                for box in tab.findChildren(QtGui.QComboBox)
                if box.accessibleName() == "View"
            )
            assert [selector.itemText(i) for i in range(selector.count())] == names
            stack = tab.findChild(QtGui.QStackedWidget)
            for i in range(len(names)):
                selector.setCurrentIndex(i)
                assert stack.currentIndex() == i
                assert shell.refresh_button.isEnabled()
                assert missing_help(stack.currentWidget()) == []
    assert pkg.writes == [] and pkg.history == []
