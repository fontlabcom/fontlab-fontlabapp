# this_file: tests/test_background_outline.py
"""Exercise the Copy Outline To Mask planner and one-step writer off-host."""

from types import SimpleNamespace as NS

import pytest
import test_angularizzle_native as f
from _embedded_masks import embed
from test_background_native import owned

import fontlabapp.core.history.glyphs as history
from fontlabapp.masters.background import mask, outline


@pytest.fixture
def host(monkeypatch):
    h = owned()
    h.native.flGlyph = NS(updatedFgGlyphs=lambda: (13,))
    h.package.fgPackage = h.font
    monkeypatch.setattr(history, "_native", h.backend.native)
    h.Layer.addShape = lambda layer, shape: layer.insertShape(len(layer.shapes), shape)
    for glyph in h.glyphs:
        glyph.isNull = False
        for layer in glyph.layers:
            for shape in layer.shapes:
                for contour in shape.contours:
                    contour.name = "outer"
    return h


@pytest.mark.parametrize("embedded", [False, True])
@pytest.mark.parametrize("replace", [False, True])
def test_copy_when_masks_exist_then_replace_or_append_without_touching_body(
    host, embedded, replace
):
    glyph = host.glyphs[0]
    if embedded:
        embed(glyph)
    layer = glyph.findLayer("Regular")
    layer.shapes.append(f.Shape(component=True))
    front = list(layer.shapes)
    front[0].contours[0].nodes()[0].nodeState |= 0x3008
    layer.anchors, layer.guidelines = [object()], [object()]
    old, component = mask.find(layer).shapes
    args = host.package, ["a"], False, replace
    rows = outline.plan(*args)
    assert rows[0].outline == 1 and rows[0].mask_after == (1 if replace else 2)
    assert outline.mask_cell(rows[0]) == "1 + 1 component"
    assert not host.events
    result = outline.apply(*args, rows)
    assert result["pending_updates"] == (13,) and result["pending_note"]
    assert result["created"] == 0 and not result["mismatches"]
    target = mask.find(layer)
    assert layer.shapes == front and layer.anchors and layer.guidelines
    assert target.shapes[:-1] == ([] if replace else [old, component])
    copy = target.shapes[-1]
    assert copy.id != front[0].id and copy.shapeData.note == front[0].shapeData.note
    assert copy.contours[0].name == "outer"
    assert (
        copy.contours[0].nodes()[0].nodeState
        == front[0].contours[0].nodes()[0].nodeState
    )
    retained = list(history.component_history(component)) if replace else []
    history_layer = layer if embedded else target
    assert history_layer.events[0] == ("history", 0)
    assert host.events == [
        (
            "notify",
            (
                outline.TITLE,
                retained + [history_layer, glyph],
                *((True,) if replace else ()),
            ),
        )
    ]


@pytest.mark.parametrize("embedded", [False, True])
def test_copy_when_all_masters_then_create_missing_masks_once_and_name_skips(
    host, embedded
):
    a, b = host.glyphs
    a.removeLayer(a.findLayer("mask.Regular"))
    bold = host.Layer("Bold", [a.findLayer("Regular").shapes[0].clone()])
    bold.glyph = a
    a.layers.append(bold)
    host.package.masters.append("Bold")
    b.findLayer("mask.Regular").isLocked = True
    if embedded:
        embed(a)
    args = host.package, ["a", "b"], True, True
    rows = outline.plan(*args)
    assert [(r.glyph.name, r.master, r.note) for r in rows if r.note] == [
        ("b", "Regular", "locked"),
        ("b", "Bold", "no layer in this master"),
    ]
    assert all(mask.find(r.layer) is None for r in rows if not r.note)
    result = outline.apply(*args, rows)
    assert result["layers"] == result["contours"] == result["created"] == 2
    assert result["glyphs"] == 1 and not result["mismatches"]
    assert len(host.events) == 1
    assert host.events[0][1][1] == [
        mask.owner(mask.find(r.layer)) for r in rows[:2]
    ] + [a]
    assert all(not mask.is_view(item) for item in host.events[0][1][1])


def test_plan_when_automatic_dependant_then_skip_before_history(host):
    host.glyphs[1].findLayer("Regular").autoLayer = True
    host.glyphs[1].findLayer("mask.Regular").shapes[1].shapeData.componentGlyph = "a"
    args = host.package, ["a", "b"], False, True
    rows = outline.plan(*args)
    assert [row.note for row in rows] == ["base of auto b", "automatic layer"]
    assert not outline.apply(*args, rows)["layers"]
    assert not host.events


def test_plan_when_mask_shared_with_locked_layer_then_skip_only_unsafe_target(host):
    a, b = host.glyphs
    locked = host.Layer("Aux")
    locked.glyph = a
    locked.isLocked = True
    locked.getMaskLayer = lambda create: a.findLayer("mask.Regular")
    a.layers.append(locked)
    args = host.package, ["a", "b"], False, True
    rows = outline.plan(*args)
    assert "locked layer Aux" in rows[0].note and not rows[1].note
    assert outline.apply(*args, rows)["layers"] == 1
    assert not a.events and b.events


def test_apply_when_preview_changed_then_refuse_before_history(host):
    args = host.package, ["a"], False, True
    rows = outline.plan(*args)
    host.glyphs[0].findLayer("Regular").isLocked = True
    with pytest.raises(ValueError, match="Refresh"):
        outline.apply(*args, rows)
    assert not host.events


def test_copy_when_native_returns_foreground_then_refuse_before_removal(host):
    glyph = embed(host.glyphs[0])
    layer = glyph.findLayer("Regular")
    view = mask.find(layer)
    assert view.getMaskLayer(True) is layer
    assert outline.refusal(view, None)
    layer.getMaskLayer = lambda create: layer if create else None
    original = list(layer.shapes)
    args = host.package, ["a"], False, True
    with pytest.raises(history.PartialWriteError, match="Edit > Undo"):
        outline.apply(*args, outline.plan(*args))
    assert layer.shapes == original


def test_copy_when_add_silently_ignored_then_read_back_names_glyph_and_master(host):
    target = host.glyphs[0].findLayer("mask.Regular")
    target.addShape = lambda shape: None
    args = host.package, ["a"], False, True
    result = outline.apply(*args, outline.plan(*args))
    assert result["mismatches"] == ["a (Regular): background has 0 contours, planned 1"]


def test_copy_when_native_keeps_same_count_then_report_unreplaced_shape(host):
    target = host.glyphs[0].findLayer("mask.Regular")
    target.shapes.pop()
    target.removeShape = target.addShape = lambda shape: None
    args = host.package, ["a"], False, True
    result = outline.apply(*args, outline.plan(*args))
    assert result["mismatches"] == ["a (Regular): background still has old shapes"]


def test_copy_when_clone_aliases_foreground_then_refuse_before_removal(host):
    glyph = embed(host.glyphs[0])
    layer = glyph.findLayer("Regular")
    shape = layer.shapes[0]
    shape.clone = lambda: shape
    original = mask.find(layer).shapes
    args = host.package, ["a"], False, True
    with pytest.raises(history.PartialWriteError, match="independent copy"):
        outline.apply(*args, outline.plan(*args))
    assert mask.find(layer).shapes == original and layer.shapes == [shape]


def test_survey_when_broadcast_to_empty_layer_then_use_selection_and_honor_deadline(
    host,
):
    layer = host.glyphs[0].findLayer("Regular")
    layer.shapes.clear()
    args = host.package, ["a"], False, True, history.scan_auto_facts(host.package)
    assert outline.survey(*args)[0].note == "no outline"
    assert outline.survey(*args, selection_count=3)[0].mask_after == 3
    with pytest.raises(TimeoutError):
        outline.survey(*args, selection_count=3, deadline=0)


def test_survey_when_two_masters_share_one_mask_then_copy_only_once(host):
    glyph = host.glyphs[0]
    shared = glyph.findLayer("mask.Regular")
    bold = host.Layer("Bold", [glyph.findLayer("Regular").shapes[0].clone()])
    bold.glyph = glyph
    bold.getMaskLayer = lambda create: shared
    glyph.layers.append(bold)
    host.package.masters.append("Bold")
    args = host.package, ["a"], True, False
    rows = outline.plan(*args)
    assert rows[1].note == "background already targeted in another master"
    result = outline.apply(*args, rows)
    assert result["layers"] == 1 and len(shared.shapes) == 3


def test_write_masks_when_detached_copies_lost_then_keep_old_mask(host):
    args = host.package, ["a"], False, True
    rows = outline.plan(*args)
    old = list(mask.find(rows[0].layer).shapes)
    with pytest.raises(history.PartialWriteError, match="outline"):
        outline.write_masks(
            outline.TITLE,
            rows,
            True,
            history.scan_auto_facts(host.package),
            lambda row: [],
        )
    assert mask.find(rows[0].layer).shapes == old


def test_embedded_write_failure_cannot_be_hidden_by_legacy_mask(host, monkeypatch):
    glyph = embed(host.glyphs[0], "Untouched")
    glyph.findLayer("mask.Regular").shapes.pop()
    layer = glyph.findLayer("Regular")
    layer.embedded = [layer.shapes[0].clone()]
    monkeypatch.setattr(type(mask.find(layer)), "addShape", lambda self, shape: None)
    args = host.package, ["a"], False, True
    result = outline.apply(*args, outline.plan(*args))
    assert result["mismatches"] == ["a (Regular): background changed during copy"]
