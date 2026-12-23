# this_file: tests/test_r14_layer_links.py
"""R14 Layer Manager previews must bind the metric links that will be written."""

import pytest

import test_studio_layer_manager as t

fresh_studios, opened, studio_qt = t.fresh_studios, t.opened, t.studio_qt


@pytest.mark.parametrize(
    "change", ["new", "slot", "source", "target", "bounds", "options"]
)
def test_twins_rechecks_linked_copy_before_history(opened, change):
    app = opened(selection=["A"])
    source = app.pkg.layer("A", "Regular")
    target = app.pkg.layer("A", "Bold")
    if change != "new":
        source.metricsLeft = "=H"
    if change == "bounds":
        source.boundingBox = t.qt().QtCore.QRectF(0, 0, 400, 700)
        target.boundingBox = t.qt().QtCore.QRectF(0, 0, 500, 700)
    panel = t.copy_mode(app, "Twins")
    panel.reselect()
    if change == "new":
        source.metricsLeft = "=H"
    elif change == "slot":
        source.metricsLeft, source.metricsRight = "", "=H"
    elif change == "source":
        source.glyph.layers[0] = source.clone()
        source.glyph.layers[0].metricsLeft = "=H"
    elif change == "target":
        target.metricsWidth = "=H"
    elif change == "bounds":
        source.boundingBox.setWidth(500)
    else:
        metrics = panel.switches[3]
        metrics.blockSignals(True)
        metrics.setChecked(False)
        metrics.blockSignals(False)
    panel.press()
    assert not app.history.calls
    assert t.text(panel.status) == t.shared_stale()
    assert not panel.apply_button.isEnabled()
    panel.reselect()
    if change == "new":
        assert "Linked sidebearings" in t.text(panel.status)
    panel.press()
    assert len(app.history.calls) == 1


@pytest.mark.parametrize(
    "change", ["new", "slot", "source", "glyph", "target", "bounds", "new_bounds"]
)
def test_deliver_rechecks_linked_copy_before_glyph_creation(opened, change):
    app, dest, made = t.deliver_app(opened, selection=("A",))
    panel = t.deliver_mode(app, "Deliver glyphs")
    source = app.pkg.layer("A", "Regular")
    if change != "new":
        source.metricsLeft = "=H"
    app.active.package = dest
    if change == "new_bounds":
        source.boundingBox = t.qt().QtCore.QRectF(0, 0, 400, 700)
    if change in ("target", "bounds"):
        dest.add("A", {"Regular": {}, "Bold": {}})
        panel.replace_box.setChecked(True)
        target = dest.layer("A", "Regular")
        source.boundingBox = t.qt().QtCore.QRectF(0, 0, 400, 700)
        target.boundingBox = t.qt().QtCore.QRectF(0, 0, 500, 700)
    panel.preview()
    if change == "new":
        source.metricsLeft = "=H"
    elif change == "slot":
        source.metricsLeft, source.metricsWidth = "", "=H"
    elif change == "source":
        source.glyph.layers[0] = source.clone()
        source.glyph.layers[0].metricsLeft = "=H"
    elif change == "glyph":
        source.glyph.metricsLeft = "=H"
    elif change == "target":
        target.metricsRight = "=H"
    elif change == "new_bounds":
        source.boundingBox.setWidth(500)
    else:
        target.boundingBox.setWidth(400)
    panel.press()
    assert not made and not app.history.calls
    assert t.text(panel.status) == "The delivery changed; click Preview again."
    panel.preview()
    panel.press()
    assert len(app.history.calls) == 1


def test_twins_partial_copy_warns_even_when_input_boxes_match(opened):
    app = opened(selection=["C"])
    source = app.pkg.layer("C", "Regular")
    target = app.pkg.layer("C", "Bold")
    target.metricsLeft = "=H"
    for layer in (source, target):
        layer.boundingBox = t.qt().QtCore.QRectF(0, 0, 400, 700)
    panel = t.copy_mode(app, "Twins")
    for box in panel.switches[1:]:
        box.setChecked(False)
    assert "Linked sidebearings stay as they are: C." in t.text(panel.status)
    panel.press()
    assert len(app.history.calls) == 1
    assert not target.shapes and target.metricsLeft == "=H"
