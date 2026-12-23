# this_file: tests/test_wp08_shell.py
"""Exercise the native PythonQt property shape when adding practical tabs."""

from types import SimpleNamespace

from _studio_qt import studio_qt  # noqa: F401


def test_first_task_when_count_is_property_then_selected(studio_qt):  # noqa: F811
    module = studio_qt.modules.appshell
    app = module.AppShell("Reports")
    studio_qt.owned.append(app)
    tabs = app.tabs
    selected = []
    app.tabs = SimpleNamespace(
        count=1,
        addTab=tabs.addTab,
        tabText=tabs.tabText,
        indexOf=tabs.indexOf,
        currentIndex=tabs.currentIndex,
        currentWidget=tabs.currentWidget,
        setCurrentIndex=lambda i: selected.append(i) or tabs.setCurrentIndex(i),
    )
    page = module.QtGui.QWidget()
    app.add_tab(SimpleNamespace(title="Report", build=lambda owner: page))
    assert selected == [0]
    assert tabs.currentWidget() is page
    assert app.strip.tabText(0) == "Report"


def test_actions_when_current_widget_is_property_then_dispatch(studio_qt):  # noqa: F811
    module = studio_qt.modules.appshell
    app = module.AppShell("Reports")
    studio_qt.owned.append(app)
    page = module.QtGui.QWidget()
    app.tabs = SimpleNamespace(currentWidget=page)
    calls = []
    app.set_actions(page, refresh=lambda: calls.append("refresh"))
    app.refresh_button.click()
    assert calls == ["refresh"]
