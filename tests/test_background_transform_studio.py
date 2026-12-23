# this_file: tests/test_background_transform_studio.py
"""Transform Background through the selected-layer and one-Undo contracts."""

import sys

import pytest
import test_background_native as background
from _contour_fakes import NShape, Pin, Point, square
from _embedded_masks import embed
from _studio_qt import studio_qt  # noqa: F401
from PySide6.QtGui import QTransform
from test_history import Native

from fontlabapp.core import edit_guards
from fontlabapp.masters.background import transform
from fontlabapp.masters.layers.selection import LayerOccurrence, LayerSelection


class Shape(NShape):
    def applyTransform(self):
        super().applyTransform()
        self.transform = QTransform()


@pytest.fixture
def selected(monkeypatch, studio_qt):  # noqa: F811
    host = background.owned()
    control = []
    for index, glyph in enumerate(host.glyphs):
        body, mask = glyph.findLayer("Regular"), glyph.findLayer("mask.Regular")
        path = square(host.events, x0=10, y0=20)
        path.nodesCount = len(path.nodes())
        mask.shapes = [
            Shape([path], transform=QTransform(), log=host.events),
            Shape(
                component=True,
                transform=QTransform.fromTranslate(5, 6),
                log=host.events,
            ),
        ]
        for number, shape in enumerate(mask.shapes):
            shape.id = index * 2 + number
        mask.anchors = [Pin("top", 20, 40, host.events)]
        object.__setattr__(mask.anchors[0], "id", 100)
        body.anchors = [Pin("owner", 80, 90, host.events)]
        control.append(LayerOccurrence(host.package, glyph, body, 1, index))
    embed(host.glyphs[0])
    monkeypatch.setattr(
        transform.layers,
        "_capture",
        lambda *_: LayerSelection((10, "Regular", "editor", 1), tuple(control)),
    )
    monkeypatch.setattr(
        transform.history, "scan_auto_facts", lambda _: transform.history.auto_facts(())
    )
    monkeypatch.setattr(edit_guards, "require_history_scope", lambda *a, **k: None)
    monkeypatch.setitem(sys.modules, "fontlab", Native(host.events, pending=(12,)))
    return control, host.events


@pytest.mark.parametrize(
    ("action", "value", "node", "component", "anchor"),
    [
        ("Scale", "150", (15, 30), (1.5, 7.5, 9), (30, 60)),
        ("Shift", "-2,5", (7.5, 20), (1, 2.5, 6), (17.5, 40)),
    ],
)
def test_transform_moves_only_masks_once_including_components_and_own_anchors(
    selected, action, value, node, component, anchor
):
    items, events = selected
    items.append(items[0])
    plan = transform.preview(action, value)
    assert not events and "2 backgrounds" in plan.summary()
    assert "modification dates of" in transform.apply(plan)
    assert [event for event in events if event[0] == "notify"] == [
        ("notify", f"{action} background", ["Regular", "mask.Regular", "a", "b"])
    ]
    for item in items[:2]:
        body = item.layer
        mask = transform.masks.find(body)
        first = mask.shapes[0].contours[0].nodes()[0]
        matrix = mask.shapes[1].transform
        assert (first.x, first.y) == node
        assert (matrix.m11(), matrix.dx(), matrix.dy()) == component
        assert (body.anchors[0].point.x(), body.anchors[0].point.y()) == (80, 90)
        assert body.shapes[0].contours[0].nodes()[0].position.x() == 0
    pin = mask.anchors[0].point
    assert (pin.x(), pin.y()) == anchor


def test_transform_when_shift_rounds_away_then_nothing_changed(selected):
    items, events = selected
    del items[1:]
    del items[0].layer.embedded[1:]
    nodes = items[0].layer.embedded[0].contours[0].nodes()
    for node in nodes:
        node.rounding = True
    message = transform.apply(transform.preview("Shift", "0.25"))
    assert nodes[0].x == 10 and events[-1][0] == "notify"
    assert "nothing changed" in message.lower() and "1 background" not in message
    assert "modification dates of" in message


@pytest.mark.parametrize("kept", ["component", "anchor", "outline"])
def test_transform_counts_only_changes_persisting_after_notification(
    selected, monkeypatch, kept
):
    items, _ = selected
    del items[0].layer.embedded[1:]
    nodes = items[0].layer.embedded[0].contours[0].nodes()
    mask = transform.masks.find(items[1].layer)
    if kept == "anchor":
        mask.shapes = []
    else:
        mask.shapes = mask.shapes[1:] if kept == "component" else mask.shapes[:1]
        mask.anchors = []
    native = sys.modules["fontlab"]
    notify = native.notifyChangesApplied

    def finish(*args):
        notify(*args)
        assert nodes[0].x == 10.25
        for node in nodes:
            node.x = round(node.x)

    monkeypatch.setattr(native, "notifyChangesApplied", finish)
    message = transform.apply(transform.preview("Shift", "0.25"))
    assert "Changed 1 background in 1 glyph." in message
    assert "Unchanged: a (Regular)" in message


def test_transform_final_count_read_error_gives_undo_guidance(selected, monkeypatch):
    _, events = selected
    geometry = transform._geometry

    def read(layer, mask):
        if any(event[0] == "notify" for event in events):
            raise RuntimeError("mask no longer readable")
        return geometry(layer, mask)

    monkeypatch.setattr(transform, "_geometry", read)
    with pytest.raises(transform.history.PartialWriteError, match="Undo"):
        transform.apply(transform.preview("Shift", "10"))


def test_transform_skips_and_names_protected_targets(selected):
    items, events = selected
    items[0].layer.isLocked = True
    plan = transform.preview("Shift", "10")
    assert "a (Regular) — locked" in plan.summary()
    assert "a (Regular) — locked" in transform.apply(plan)
    assert events[-1] == ("notify", "Shift background", ["mask.Regular", "b"])
    items[1].layer.autoLayer = True
    with pytest.raises(ValueError, match="b .*automatic"):
        transform.preview("Shift", "10")


def test_transform_refuses_changed_mask_before_history(selected):
    items, events = selected
    plan = transform.preview("Scale", "80")
    items[0].layer.embedded[0].contours[0].nodes()[-1].x = 30
    with pytest.raises(ValueError, match="changed"):
        transform.apply(plan)
    assert all(item[0] != "notify" for item in events)


def test_transform_reports_unstored_edit(selected, monkeypatch):
    items, _ = selected
    monkeypatch.setattr(items[0].layer.embedded[0], "applyTransform", lambda: None)
    with pytest.raises(RuntimeError, match="did not store"):
        transform.apply(transform.preview("Scale", "80"))


@pytest.mark.parametrize("text", ["", "NaN", "inf", "0", "-1", "abc", "100"])
def test_transform_bad_scale_never_opens_history(selected, text):
    with pytest.raises(ValueError):
        transform.preview("Scale", text)
    assert not selected[1]


def test_transform_checks_entire_background_after_notification(selected, monkeypatch):
    items, _ = selected
    body = items[0].layer
    last = body.embedded[0].contours[0].nodes()[-1]
    monkeypatch.setattr(body, "update", lambda: setattr(last, "x", 10))
    with pytest.raises(RuntimeError, match="did not store.*a .Regular"):
        transform.apply(transform.preview("Shift", "35"))


def test_linked_foreground_checks_both_backgrounds_after_one_notification(selected):
    items, events = selected
    items[0].layer.metricsLeft = "=H"
    message = transform.apply(transform.preview("Shift", "35"))
    assert "Changed 2 backgrounds in 2 glyphs." in message
    assert [event for event in events if event[0] == "notify"] == [
        ("notify", "Shift background", ["Regular", "mask.Regular", "a", "b"])
    ]
    for item in items:
        mask = transform.masks.find(item.layer)
        assert mask.shapes[0].contours[0].nodes()[-1].x == 45


def test_linked_foreground_advance_cannot_hide_reverted_mask_node(selected, monkeypatch):
    items, _ = selected
    del items[1:]
    body = items[0].layer
    body.metricsLeft = "=H"
    body.advanceWidth = 500
    last = body.embedded[0].contours[0].nodes()[-1]

    def settle():
        body.advanceWidth = 505
        last.x = 10

    monkeypatch.setattr(body, "update", settle)
    with pytest.raises(RuntimeError, match="did not store.*a .Regular"):
        transform.apply(transform.preview("Shift", "35"))
    assert body.advanceWidth == 505 and last.x == 10


def test_transform_skips_same_shape_as_foreground(selected):
    items, _ = selected
    body = items[0].layer
    body.embedded[:] = body.shapes
    plan = transform.preview("Scale", "150")
    assert "belongs to the foreground" in plan.summary()
    transform.apply(plan)
    assert body.shapes[0].contours[0].nodes()[1].position.x() == 200


def test_transform_skips_background_with_anchor_that_cannot_redo(selected):
    items, _ = selected
    mask = transform.masks.find(items[1].layer)
    mask.anchors[0].point = Point(20, 0)
    plan = transform.preview("Shift", "-20")
    assert "prevent Redo" in plan.summary()
    assert plan.targets == ("a (Regular)",)
