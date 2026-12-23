# this_file: tests/test_identity_dialog_page.py
"""Task dialogs as Fly pages: areas, one status text, and an unchanged write guard."""

import importlib
import sys
from types import SimpleNamespace as NS

import pytest
from _studio_qt import studio_qt  # noqa: F401
from PySide6.QtTest import QTest


@pytest.fixture
def setup(studio_qt, monkeypatch):  # noqa: F811
    for name in ("dialog_page", "identity_tools"):
        monkeypatch.delitem(sys.modules, "fontlabapp.fontui." + name, raising=False)
    module = importlib.import_module("fontlabapp.fontui.identity_tools")
    pages = importlib.import_module("fontlabapp.fontui.dialog_page")
    gui, help_ = module.QtGui, module.set_help
    package = NS(id=7, master="Regular", defaultMaster="Regular")
    state = NS(package=package, calls=[], shown=[])
    monkeypatch.setattr(module.fontui, "app_shell", studio_qt.modules.appshell.AppShell)

    class Preview(studio_qt.modules.lifecycle.Owned):
        def load(self, name, layer):
            state.shown.append((name, layer))

    monkeypatch.setattr(
        module.fontui, "glyph_view", lambda font, **kw: Preview(kw["parent"])
    )

    class Task(gui.QDialog):
        """One control in each area, a glyph list and a result table."""

        def __init__(self, parent):
            super().__init__(parent)
            page = pages.DialogPage(self)
            self.names = page.add_selection()
            self.kind = help_(gui.QComboBox(), "Kind", "Chooses what to change.")
            self.kind.addItems(["One", "Two"])
            self.field = help_(gui.QLineEdit(), "Text", "The text to write.")
            self.safe = help_(gui.QCheckBox("Keep"), "Keep", "Keeps the old value too.")
            self.table = help_(gui.QTableWidget(2, 1), "Rows", "The planned changes.")
            for row, name in enumerate("AB"):
                self.table.setItem(row, 0, gui.QTableWidgetItem(name))
            self.table.setEditTriggers(gui.QAbstractItemView.NoEditTriggers)
            page.view_only(self.table)
            page.inputs.addWidget(self.kind)
            page.process.addWidget(self.field)
            page.process.addWidget(self.table, 1)
            page.extras.addWidget(self.safe)
            page.show_names(self.names, ["A", "B"])
            self.field.textChanged.connect(lambda *args: self.refresh())

        def reload(self):
            state.calls.append("reload")

        def refresh(self):
            self.status.setText(f"{self.field.text() or 'nothing'} planned")

        def apply(self):
            state.calls.append("apply")
            self.status.setText("Applied")

        def closeEvent(self, event):
            self.page.close()
            super().closeEvent(event)

    def target(panel):
        return panel.page.glyph(panel.names), None

    routes = [
        module.Route(t, Task, apply="apply", glyph_column=0, preview_target=target)
        for t in ("First", "Second")
    ]
    app = module.show(
        "Tasks",
        routes,
        preview="tglyph",
        font={"A": 1, "B": 2},
        package=lambda: state.package,
    )
    studio_qt.owned.append(app)
    return NS(app=app, state=state, qt=studio_qt, module=module)


def test_page_when_built_then_areas_help_and_no_second_buttons(setup):
    from fontlabapp.qt.help import missing_help

    app = setup.app
    for index, owner in enumerate(app.route_panels):
        app.tabs.setCurrentIndex(index)
        assert sorted(owner.page.areas) == ["extras", "inputs", "process"]
        assert app.sidebar.isVisible(), "The Options button must reach the page"
        assert missing_help(app.widget) == []
        for name in ("reload_button", "apply_button", "close_button", "status"):
            assert getattr(owner.panel, name).isHidden(), name
    assert setup.state.shown[-1] == ("A", "Regular"), "The first glyph shows at once"


@pytest.mark.parametrize("control", ["kind", "field", "safe", "cell"])
def test_apply_when_any_area_changed_after_preview_then_refused(setup, control):
    app, panel = setup.app, setup.app.route_panels[0].panel
    app._run_action("preview")
    assert app.apply_button.isEnabled()
    if control == "kind":
        panel.kind.setCurrentIndex(1)
    elif control == "field":
        panel.field.setText("x")
        assert not app.apply_button.isEnabled(), "The status text updates the button"
    elif control == "safe":
        panel.safe.setChecked(True)
    else:
        panel.table.item(0, 0).setText("Z")
    app._run_action("apply")
    assert setup.state.calls == []
    app._run_action("preview")
    app._run_action("apply")
    assert setup.state.calls == ["apply"] and app.status.text() == "Applied"


def test_rows_when_clicked_then_preview_changes_and_plan_stays_accepted(setup):
    app, panel = setup.app, setup.app.route_panels[0].panel
    app._run_action("preview")
    for view in (panel.table, panel.names):
        for row, name in ((1, "B"), (0, "A")):
            index = view.model().index(row, 0)
            QTest.mouseClick(
                view.viewport(),
                setup.qt.QtCore.Qt.LeftButton,
                pos=view.visualRect(index).center(),
            )
            assert setup.state.shown[-1] == (name, "Regular")
    app._run_action("apply")
    assert setup.state.calls == ["apply"]


def test_status_when_tab_changes_then_shows_the_text_of_that_tab(setup):
    app = setup.app
    first, second = (owner.panel for owner in app.route_panels)
    first.field.setText("one")
    second.field.setText("two")
    assert app.status.text() == "one planned", "A hidden tab stays silent"
    app.tabs.setCurrentIndex(1)
    assert app.status.text() == "two planned"
    second.status.setText("")
    app.tabs.setCurrentIndex(0)
    app.tabs.setCurrentIndex(1)
    assert app.status.text() == "Ready."


def test_continue_when_refresh_would_discard_then_sits_in_the_bar_until_answered(setup):
    app, panel = setup.app, setup.app.route_panels[0].panel
    bar = app.action_bar
    assert app.discard_button.isHidden()
    assert bar.indexOf(app.status) < bar.indexOf(app.discard_button)
    assert bar.indexOf(app.discard_button) < bar.indexOf(app.refresh_button)
    panel.field.setText("x")
    app._run_action("refresh")
    assert app.discard_button.isVisible() and setup.state.calls == []
    app.set_status("Still asking")
    assert app.discard_button.isVisible(), "Other messages do not answer the question"
    app.discard_button.click()
    assert app.discard_button.isHidden() and setup.state.calls == ["reload"]
    panel.kind.setCurrentIndex(1)
    app._run_action("refresh")
    assert app.discard_button.isVisible()
    app.tabs.setCurrentIndex(1)
    assert app.discard_button.isHidden(), "The question belongs to one tab"


def test_close_when_window_closes_then_pages_close(setup):
    pages = [owner.page for owner in setup.app.route_panels]
    setup.app.close()
    assert all(page._close_complete for page in pages)
