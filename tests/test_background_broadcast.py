# this_file: tests/test_background_broadcast.py
"""Selection To All Backgrounds with the editor and Font window kept distinct."""

from copy import deepcopy
from types import SimpleNamespace as NS

import pytest
from PySide6.QtGui import QTransform

from fontlabapp.masters.background import broadcast as b


def _shape():
    def contour(selected):
        nodes = [
            NS(x=i, y=0, type="on", selected=flag, nodeState=8, name="n")
            for i, flag in enumerate(selected)
        ]
        return NS(name="edge", closed=True, nodes=lambda: nodes)

    shape = NS(
        id=1,
        transform=QTransform(),
        shapeData=NS(id=2, name="source", note="note"),
        isComponent=False,
        contours=[contour([True, False]), contour([True, True]), contour([])],
    )

    def clone():
        copy = deepcopy(shape)
        copy.id, copy.shapeData.id, copy.shapeData.note = 3, 4, ""
        copy.removeContour = copy.contours.remove
        for before, after in zip(shape.contours, copy.contours, strict=True):
            nodes = deepcopy(before.nodes())
            for node in nodes:
                node.name, node.nodeState = "", 0
            after.nodes = lambda nodes=nodes: nodes
        return copy

    shape.clone = clone
    return shape


@pytest.fixture
def font(monkeypatch):
    glyphs, changes = {}, []
    for i, name in enumerate(("a", "b", "c")):
        glyph = NS(
            id=i,
            name=name,
            isNull=False,
            layers=[],
            currentHistoryState=lambda: 0,
            checkInitHistoryState=lambda index: None,
        )
        glyphs[name] = glyph
        glyph.findLayer = lambda master, g=glyph: next(
            (x for x in g.layers if x.name == master), None
        )
        for j, master in enumerate(("Regular", "Bold")):
            layer = NS(
                id=i * 10 + j,
                name=master,
                glyph=glyph,
                shapes=[],
                isMaskLayer=False,
                isValid=True,
                isNull=False,
                isService=False,
                autoLayer=False,
                isLocked=False,
                hasEmbeddedMask=False,
                checkInitHistoryState=lambda index: None,
            )
            glyph.layers.append(layer)
            mask = NS(
                id=layer.id,
                name=master,
                ownerLayer=layer,
                isGeometryView=True,
                isMaskLayer=True,
                isNull=False,
                isValid=True,
                isLocked=False,
                autoLayer=False,
                glyph=glyph,
                shapes=[],
                changed=lambda: None,
                update=lambda: True,
            )
            mask.removeShape = mask.shapes.remove
            mask.addShape = mask.shapes.append
            layer.getMaskLayer = lambda create, view=mask: (
                view if create or view.shapes else None
            )
    package = NS(
        id=7,
        master="Regular",
        masters=["Regular", "Bold"],
        findName=glyphs.get,
        fgPackage=NS(glyphs=[NS(name=name) for name in glyphs]),
    )
    a = glyphs["a"]
    source = a.layers[0]
    source.shapes = [
        _shape(),
        NS(isComponent=True, shapeData=NS(componentGlyph="base")),
    ]
    editor = NS(
        context=(7, "Regular", "editor", 12),
        occurrences=(NS(package=package, glyph=a, layer=source),),
    )
    monkeypatch.setattr(b.selection, "capture", lambda deadline: editor)
    monkeypatch.setattr(
        b.scripting,
        "current_package",
        lambda expected: package if package.id == expected else None,
    )

    def require_window(expected):
        if editor.context[2] != "font":
            raise ValueError("Wrong window")

    monkeypatch.setattr(b.edit_guards, "require_selection_window", require_window)
    native = NS(
        flGlyph=NS(updatedFgGlyphs=lambda: [90]),
        flItems=lambda: NS(notifyChangesApplied=lambda *args: changes.append(args)),
    )
    qt = NS(QtCore=NS(QDateTime=NS(currentDateTimeUtc=lambda: 123)))
    monkeypatch.setattr(
        b.history, "_native", {"fontlab": native, "PythonQt": qt}.__getitem__
    )
    return glyphs, editor, changes


def test_whole_contours_replace_backgrounds_in_current_master_in_one_step(font):
    glyphs, editor, changes = font
    source = glyphs["a"].layers[0].shapes[0]
    old = glyphs["b"].layers[0].getMaskLayer(True)
    component = NS(id=99, isComponent=True, shapeData=NS(builder=object()))
    old.shapes.append(component)
    glyphs["c"].layers[0].isLocked = True
    plan = b.preview()
    assert plan.contours == 1 and plan.replaced == 1
    assert "c (Regular) — locked" in plan.summary()
    with pytest.raises(b.WrongWindow, match="Font window"):
        b.replace_backgrounds(plan)
    assert not changes and old.shapes == [component]
    editor.context = (7, "Regular", "font", 13)
    for node in source.contours[1].nodes():
        node.selected = False
    assert b.preview(plan) == plan
    disclosure = {}
    status = b.replace_backgrounds(plan, disclosure=disclosure)
    assert "Updated 2 backgrounds." in status
    assert "c (Regular) — locked" in status and disclosure["pending_updates"] == (90,)
    [(title, notified, deep)] = changes
    assert title == b.TITLE and deep
    assert notified[:3] == [component, component.shapeData, component.shapeData.builder]
    assert all(not getattr(item, "isGeometryView", False) for item in notified)
    for name in ("a", "b"):
        regular, bold = glyphs[name].layers
        [copy] = regular.getMaskLayer(False).shapes
        [contour] = copy.contours
        assert [(node.name, node.nodeState) for node in contour.nodes()] == [
            ("n", 8)
        ] * 2
        assert copy.shapeData.note == "note" and copy is not source
        assert bold.getMaskLayer(False) is None
    assert (
        len(source.contours) == 3 and glyphs["c"].layers[0].getMaskLayer(False) is None
    )


def test_scope_refresh_in_font_window_and_automatic_dependants(font):
    glyphs, editor, changes = font
    glyphs["c"].layers[0].autoLayer = True
    glyphs["c"].layers[0].shapes = [
        NS(isComponent=True, shapeData=NS(componentGlyph="b"))
    ]
    plan = b.preview()
    editor.context = (7, "Regular", "font", 13)
    all_masters = b.preview(plan, all_masters=True)
    assert len(all_masters.rows) == 2
    assert "b (Bold) — base of auto c" in all_masters.skipped
    b.replace_backgrounds(all_masters)
    assert len(changes) == 1
    assert all(layer.getMaskLayer(False) for layer in glyphs["a"].layers)
    assert all(layer.getMaskLayer(False) is None for layer in glyphs["b"].layers)


def test_refresh_rejects_empty_selection_and_apply_refuses_stale_geometry(font):
    glyphs, editor, changes = font
    plan = b.preview()
    node = glyphs["a"].layers[0].shapes[0].contours[1].nodes()[0]
    node.selected = False
    with pytest.raises(ValueError, match="fully selected"):
        b.preview(plan)
    editor.context = (7, "Regular", "font", 13)
    node.x += 1
    with pytest.raises(ValueError, match="changed"):
        b.replace_backgrounds(plan)
    assert not changes


def test_missing_background_after_write_reports_undo(font):
    glyphs, editor, changes = font
    glyphs["b"].layers[0].getMaskLayer(True).addShape = lambda shape: None
    plan = b.preview()
    editor.context = (7, "Regular", "font", 13)
    with pytest.raises(RuntimeError, match=r"b \(Regular\).*Edit > Undo"):
        b.replace_backgrounds(plan)
    assert len(changes) == 1


def test_shared_mask_in_two_masters_is_written_once(font):
    glyphs, editor, changes = font
    regular, bold = glyphs["a"].layers
    shared = regular.getMaskLayer(True)
    shared.isGeometryView = False
    shared.id = 987
    shared.checkInitHistoryState = lambda index: None
    shared.shapes.append(_shape())
    bold.getMaskLayer = regular.getMaskLayer
    plan = b.preview(all_masters=True)
    assert "a (Bold) — background already targeted in another master" in plan.skipped
    editor.context = (7, "Regular", "font", 13)
    b.replace_backgrounds(plan)
    [(_, notified)] = changes
    assert sum(item is shared for item in notified) == 1


def test_history_change_after_preview_stops_before_writing(font):
    glyphs, editor, changes = font
    plan = b.preview()
    glyphs["b"].currentHistoryState = lambda: 1
    editor.context = (7, "Regular", "font", 13)
    with pytest.raises(ValueError, match="changed"):
        b.replace_backgrounds(plan)
    assert not changes


@pytest.mark.parametrize("change", ["transform", "closed"])
def test_source_shape_change_after_preview_stops_before_writing(font, change):
    glyphs, editor, changes = font
    plan = b.preview()
    shape = glyphs["a"].layers[0].shapes[0]
    if change == "transform":
        shape.transform = QTransform.fromTranslate(200, 20)
    else:
        shape.contours[1].closed = False
    editor.context = (7, "Regular", "font", 13)
    with pytest.raises(ValueError, match="changed"):
        b.replace_backgrounds(plan)
    assert not changes
