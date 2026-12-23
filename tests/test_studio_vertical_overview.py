# this_file: tests/test_studio_vertical_overview.py
"""Read-only Masters Overview and the explicit current-master action."""

import sys
from types import SimpleNamespace as NS

import pytest
from _studio_qt import studio_qt  # noqa: F401
from test_studio_vertical_metrics import (
    Package,
    fresh_studios,  # noqa: F401
    opened,  # noqa: F401
)


@pytest.fixture
def overview(opened, monkeypatch):  # noqa: F811
    app = opened()
    panel = app.panels["Overview"]
    app.shell.tabs.setCurrentWidget(panel.widget)
    locations = {"Regular": {"Wt": 400}, "Bold": {"Wt": 700}}
    app.pkg.axes = [NS(name="Weight", tag="wght", shortName="Wt")]
    monkeypatch.setattr(Package, "location", lambda self, m: locations[m])
    app.pkg.values["Bold"]["descender_value"] = -250
    updates = []
    monkeypatch.setattr(
        sys.modules["fontlab"],
        "UpdateAll",
        lambda: updates.append(app.pkg.master),
        raising=False,
    )
    app.log.clear()
    app.shell.refresh_button.click()
    return app, panel, updates


def test_overview_when_displayed_then_font_order_highlights_and_explicit_switch(
    overview,
):
    from PythonQt import QtCore

    from fontlabapp.qt.help import missing_help

    app, panel, updates = overview
    view = panel.view
    assert missing_help(panel.widget) == []
    assert "Weight (wght)" in panel.subtitle.text()
    assert [view.item(0, c).text() for c in range(7)] == [
        "Regular  (current)",
        "wght 400",
        "750",
        "700",
        "500",
        "-250",
        "0°",
    ]
    assert view.item(1, 6).text() == "-12°"
    assert view.item(0, 0).font().bold() and not view.item(1, 0).font().bold()
    assert view.item(1, 6).font().bold() and not view.item(1, 5).font().bold()
    assert view.item(1, 6).foreground() == view.palette().link()
    assert view.item(1, 5).foreground() != view.palette().link()
    assert not view.item(0, 2).flags() & QtCore.Qt.ItemIsEditable
    assert not view.horizontalHeader().stretchLastSection()
    assert app.pkg.master == "Regular" and updates == []
    view.cellDoubleClicked.emit(1, 2)
    assert app.pkg.master == app.tool.current == "Bold"
    assert view.item(1, 0).text() == "Bold  (current)"
    assert ("set_layer", "Bold") in app.preview.calls
    assert (
        updates == ["Bold"] and not app.log and not app.writes and not app.history.calls
    )


@pytest.mark.parametrize(
    "change",
    ["font", "master", "order", "metric", "axis", "location", "angle", "during"],
)
def test_overview_when_source_changes_then_double_click_clears_and_refuses(
    overview, change, monkeypatch
):
    from fontlabapp.studios._kerning_app import capture_source

    app, panel, updates = overview
    pkg = app.pkg
    active = [pkg]
    app.shell._package = capture_source(lambda: active[0])
    if change == "font":
        active[0] = NS(id=8, master="Regular", masters=pkg.masters)
    elif change == "master":
        pkg.master = "Bold"
    elif change == "order":
        pkg.masters.reverse()
    elif change == "metric":
        pkg.values["Regular"]["ascender_value"] += 1
    elif change == "axis":
        pkg.axes[0].name = "Mass"
    elif change == "location":
        pkg.location("Bold")["Wt"] = 701
    elif change == "angle":
        pkg.angles["Bold"] = -10
    else:
        metrics = sys.modules["fontlab"].FontMetrics

        def switch(package, master):
            active[0] = NS(id=8)
            return metrics(package, master)

        monkeypatch.setattr(sys.modules["fontlab"], "FontMetrics", switch)
    original = pkg.master
    panel.view.cellDoubleClicked.emit(1, 0)
    assert not updates and pkg.master == original and panel.view.rowCount() == 0
    assert (
        "refresh" in panel.subtitle.text().lower()
        or "reopen" in panel.subtitle.text().lower()
    )


def test_overview_when_edits_staged_then_refresh_and_activation_preserve_them(overview):
    app, panel, updates = overview
    grid = app.panels["Metrics table"].grid
    grid.set_cell(0, 1, "753")
    app.shell.refresh_button.click()
    panel.view.cellDoubleClicked.emit(1, 0)
    assert grid.cell(0, 1) == "753" and app.pkg.master == "Regular"
    assert not updates and "edits" in app.shell.status.text()


@pytest.mark.parametrize("refusal", ["Bold", "Regular"])
def test_angles_when_switch_or_restore_ignored_then_no_usable_read(
    overview, monkeypatch, refusal
):
    from fontlabapp.core.scripting import masters_api

    app, panel, updates = overview
    switch = Package.setMaster

    def refuse(self, master, notify=True):
        if master != refusal:
            switch(self, master, notify)

    monkeypatch.setattr(Package, "setMaster", refuse)
    with pytest.raises(ValueError, match=refusal):
        masters_api().italic_angles(app.pkg, app.pkg.masters)
    app.pkg.master = "Regular"
    app.shell.refresh_button.click()
    assert panel.view.rowCount() == 0 and not updates
    assert refusal in panel.subtitle.text()
