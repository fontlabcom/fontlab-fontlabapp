# this_file: tests/test_kerning_batch_help.py
"""Kerning Batch opens on the selection and routes each action to its own table."""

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
    assert shell.preview.text == "/A/period"
    assert shell.tabs.count() == 5 and shell.about.text()
    for index in range(shell.tabs.count()):
        shell.tabs.setCurrentIndex(index)
        assert missing_help(shell.widget) == []
        assert not any(
            button.isVisible()
            for button in shell.tabs.findChildren(QtGui.QPushButton)
            if button.text() in ("Refresh", "Copy")
        )
    panels = [view.__self__ for view in shell.kerning_tool.views]
    copy = panels[4]
    shell.tabs.setCurrentWidget(copy.widget)
    assert not shell.apply_button.isEnabled()
    copy.targets.set_ticked({0})
    assert shell.apply_button.isEnabled()
    if not consolidated:
        assert panels[5].names == ["A", "period"]
        shell.tabs.setCurrentIndex(0)
        selector = next(
            box
            for box in shell.tabs.currentWidget().findChildren(QtGui.QComboBox)
            if box.itemText(0) == "Round"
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
        selector.setCurrentIndex(0)
        assert shell.apply_button.text() == "Round"
