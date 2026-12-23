# this_file: tests/test_vertical_zones_scope.py
"""Vertical Metrics zone drafts and read-only node scans in the studio shell."""

import importlib
import sys

from PySide6.QtCore import Qt
from _studio_qt import studio_qt  # noqa: F401
from test_studio_vertical_metrics import (
    PKG,
    Package,
    apply_button,
    fresh_studios,  # noqa: F401
    opened,  # noqa: F401
)


def test_scope_change_keeps_manual_edits_before_and_after_measurement(opened):
    app = opened()
    panel = app.panels["Zones"]
    panel.grid.set_cell(0, 2, "17")
    panel.scope.setCurrentIndex(1)
    panel.overshoots()
    panel.grid.set_cell(0, 2, "15")  # edit the new caps zone
    panel.scope.setCurrentIndex(0)
    assert panel.measured == {} and panel.suggested.count() == 0
    assert panel.editor.pending() == ("Regular",)
    assert {z.name: z.width for z in panel.editor.zones("Regular").top} == {
        "x-height": 17,
        "caps": 15,
    }
    apply_button(panel).click()
    assert app.writes[-1][2] == ["Regular"]


def test_scope_change_then_new_measurement_does_not_apply_hidden_master(opened):
    app = opened()
    panel = app.panels["Zones"]
    panel.scope.setCurrentIndex(1)
    panel.overshoots()
    panel.scope.setCurrentIndex(0)
    assert not apply_button(panel).isEnabled()
    panel.overshoots()
    apply_button(panel).click()
    assert app.writes[-1][2] == ["Regular"]


def test_stale_zone_refusal_allows_refresh_and_remeasure(opened):
    from fontlabapp.metrics.zones.native import STALE_TEXT

    app = opened()
    panel = app.panels["Zones"]
    panel.overshoots()
    app.found.zone_native.STALE_TEXT = STALE_TEXT
    app.found.zone_native.fail = ValueError(STALE_TEXT)
    apply_button(panel).click()
    assert not panel.locked and not panel.can_apply
    assert "Refresh" in app.tool.status
    app.found.zone_native.fail = None
    app.shell.refresh_button.click()
    assert panel.editor.pending() == ()
    panel.overshoots()
    apply_button(panel).click()
    assert app.writes[-1][2] == ["Regular"]


def test_nodes_each_rescan_uses_selection_or_whole_font_without_current_glyph(opened):
    app = opened(selection=())
    panel = app.panels["Diagram"]
    app.tool.selected_names = lambda: ["x"]  # generic helper's current glyph fallback
    panel.rescan()
    assert panel.status.text().startswith("7 glyphs")
    sys.modules["FL"].fl.Selected = lambda i: i == 2  # x
    panel.tolerance.setValue(3)
    assert panel.status.text().startswith("1 glyph ×") and not panel.rows
    sys.modules["FL"].fl.Selected = lambda i: False
    panel.tolerance.setValue(4)
    assert panel.status.text().startswith("7 glyphs")


def test_nodes_double_click_selects_only_sorted_hit_and_offsets_red(opened):
    app = opened(selection=())
    panel = app.panels["Diagram"]
    panel.tolerance.setValue(10)
    table = panel.grid.view
    table.sortItems(0, Qt.DescendingOrder)
    hit = table.item(0, 0).text().split(" · ")[0]
    assert hit != panel.rows[0][0]
    table.cellDoubleClicked.emit(0, 4)
    assert app.selected == [([hit], 7)]
    assert table.item(0, 4).foreground().color().name() == "#dd3333"


def test_nodes_refresh_follows_active_font_but_keeps_writers_bound(opened, monkeypatch):
    app = opened(selection=())
    panel = app.panels["Diagram"]
    app.shell.tabs.setCurrentWidget(panel.widget)
    diagram = importlib.import_module(f"{PKG}.diagram")
    other = Package([])
    other.id = 8
    monkeypatch.setattr(diagram, "current_package", lambda: other)

    def refused():
        raise ValueError("The original font is no longer current.")

    app.shell.package = refused
    panel.grid.view.cellDoubleClicked.emit(0, 0)
    assert not app.selected
    app.shell.refresh_button.click()
    assert panel.package_id == 8 and app.tool.package is app.pkg
    panel.grid.view.cellDoubleClicked.emit(0, 0)
    assert app.selected == [(["O"], 8)]
    monkeypatch.setattr(diagram, "current_package", lambda: None)
    panel.tolerance.setValue(5)
    assert not panel.rows and not panel.grid.count()


def test_invalid_manual_draft_blocks_refresh_and_master_switch(opened):
    app = opened()
    panel = app.panels["Zones"]
    panel.grid.set_cell(0, 2, "?")
    assert panel.dirty() and not apply_button(panel).isEnabled()
    app.shell.refresh_button.click()
    assert panel.grid.cell(0, 2) == "?"
    panel.grid.set_cell(0, 2, "8")
    assert not panel.dirty()


def test_stale_geometry_leaves_manual_draft_guarded(opened):
    app = opened()
    panel = app.panels["Zones"]
    panel.grid.set_cell(0, 2, "17")
    panel.overshoots()
    app.pkg.glyphs["o"].layers["Regular"].span = (-11, 511)
    apply_button(panel).click()
    assert panel.dirty() and not panel.measured
    assert panel.grid.cell(0, 2) == "17"


def test_zone_move_then_edit_and_change_scope_preserves_tagged_origin(opened):
    panel = opened().panels["Zones"]
    panel.overshoots()
    panel.grid.set_cell(0, 1, "400")
    panel.grid.set_cell(0, 2, "15")
    panel.scope.setCurrentIndex(1)
    caps, x_height = panel.editor.zones("Regular").top
    assert (x_height.name, x_height.width) == ("x-height", 8)
    assert x_height.origin is not None
    assert (caps.name, caps.position, caps.width, caps.origin) == (
        "caps",
        400,
        15,
        None,
    )


def test_zone_move_then_remove_deletes_only_selected_row(opened):
    panel = opened().panels["Zones"]
    panel.overshoots()
    panel.grid.set_cell(0, 1, "400")
    panel.grid.select(0)
    panel.remove()
    (remaining,) = panel.editor.zones("Regular").top
    assert remaining.name == "x-height" and remaining.origin is not None
