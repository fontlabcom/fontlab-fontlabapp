# this_file: tests/test_guide_studio.py
"""Exercise all five Guide Studio actions with Qt and the original guide writers."""

import sys
from copy import deepcopy
from itertools import count
from math import atan2, radians
from types import SimpleNamespace as NS

import pytest
from _studio_qt import isolated_studio_modules, studio_qt  # noqa: F401
from PySide6.QtCore import QPointF, Qt

from fontlabapp.guides.inspect.model import glyph_guides, guide_record
from fontlabapp.qt.help import missing_help


@pytest.fixture(autouse=True)
def fresh_pages(monkeypatch):
    """Bind the page classes to this test's offscreen Owned base."""
    from fontlabapp import fontui, studios

    key = "fontlabapp.fontui.guide_studio"
    monkeypatch.setitem(studios._REGISTRY, "Guide Studio", [])
    monkeypatch.delitem(sys.modules, key, raising=False)
    monkeypatch.delitem(vars(fontui), "guide_studio", raising=False)
    yield
    sys.modules.pop(key, None)
    vars(fontui).pop("guide_studio", None)


def records(layer):
    return [guide_record(g) for g in glyph_guides(layer)]


@pytest.fixture
def studio(studio_qt, isolated_studio_modules, monkeypatch):  # noqa: F811
    from fontlabapp.guides.inspect import model
    from fontlabapp.studios.guide_studio import show

    history = []
    ids = count(1)

    def guide(x, y, angle, name):
        return NS(
            id=next(ids),
            centerPoint=QPointF(x, y),
            angle=radians(angle),
            name=name,
            isHint=False,
        )

    def make(line, *args):
        if not args:
            return deepcopy(line)
        g = guide(line.x1(), line.y1(), 0, "")
        g.angle = atan2(line.dy(), line.dx())
        return g

    def layer(name, width, guides):
        return NS(
            name=name,
            advanceWidth=width,
            shapes=[],
            guidelines=guides,
            autoLayer=False,
            isNull=False,
            checkInitHistoryState=lambda n: None,
            removeGuides=lambda h, v: guides.__setitem__(
                slice(None), [g for g in guides if g.isHint]
            ),
            appendGuidelines=guides.extend,
        )

    def glyph(name):
        regular = layer(
            "Regular",
            300,
            [
                guide(20, 0, 90, "Stem"),
                guide(0, 80, 0, "Cap"),
                NS(id=next(ids), isHint=True),
            ],
        )
        bold = layer("Bold", 600, [guide(0, 0, 0, "Grid H 1")])
        return NS(
            name=name,
            layers=[regular, bold],
            isNull=False,
            checkInitHistoryState=lambda n: None,
            findLayer={"Regular": regular, "Bold": bold}.get,
        )

    a, b = glyph("A"), glyph("B")
    font = NS(
        id=7,
        master="Regular",
        masters=["Regular", "Bold"],
        findName={"A": a, "B": b}.get,
        fgPackage=NS(glyphs=[NS(name="A"), NS(name="B")]),
    )
    selected = [a, b]
    monkeypatch.setattr(model, "selected_glyphs", lambda p: selected)
    native = NS(
        flGuideLine=make,
        UpdateAll=lambda: None,
        flGlyph=NS(updatedFgGlyphs=lambda: ()),
        flItems=lambda: NS(
            notifyChangesApplied=lambda title, items: history.append((title, items))
        ),
        FontMetrics=lambda p, m: NS(
            xHeight=500, capsHeight=700, descender=-200, ascender=800
        ),
    )
    monkeypatch.setitem(sys.modules, "fontlab", native)
    shell = show(parent=None, package=lambda: font)
    studio_qt.owned.append(shell)
    return NS(shell=shell, history=history, a=a, b=b, font=font, selected=selected)


def test_tabs_help_no_font_or_selection(studio_qt, isolated_studio_modules):  # noqa: F811
    from fontlabapp.studios.guide_studio import show

    shell = show(package=lambda: None)
    studio_qt.owned.append(shell)
    for i, title in enumerate(("Copy", "Edit", "Create", "Clear", "About")):
        shell.tabs.setCurrentIndex(i)
        assert shell.widget.width() >= shell.widget.minimumSizeHint().width()
        assert shell.tabs.tabText(i) == title
        assert missing_help(shell.tabs.widget(i)) == []
        assert not shell.apply_button.isEnabled()
        if i < 4:
            assert "Open a font" in shell.status.text()
    assert missing_help(shell.widget) == []


def test_copy_merge_replace_and_width_refusal(studio):
    shell = studio.shell
    tab = shell.children[0]
    assert shell.apply_button.isEnabled(), shell.status.text()
    assert not studio.history
    studio.b.layers[1].advanceWidth = 0
    shell.apply_button.click()
    assert not studio.history and not shell.apply_button.isEnabled()
    shell.preview_button.click()
    assert "skipped" in tab.table.item(2, 1).text()
    shell.apply_button.click()
    assert records(studio.a.layers[1]) == [
        (0, 0, 0, "Grid H 1"),
        (40, 0, 90, "Stem"),
        (0, 80, 0, "Cap"),
    ]
    assert len(records(studio.b.layers[1])) == 1
    tab.mode.setCurrentIndex(1)
    tab.scale.setChecked(False)
    tab.targets.item(1).setCheckState(Qt.Unchecked)
    assert not shell.apply_button.isEnabled()
    tab.targets.item(1).setCheckState(Qt.Checked)
    shell.apply_button.click()
    assert (
        records(studio.a.layers[1])
        == records(studio.b.layers[1])
        == records(studio.a.layers[0])
    )
    assert [title for title, _ in studio.history] == ["Copy Guides Between Masters"] * 2


def test_edit_first_glyph_all_masters_and_stale_refusal(studio):
    shell = studio.shell
    shell.tabs.setCurrentIndex(1)
    tab = shell.children[1]
    tab.scope.setCurrentIndex(1)
    tab.table.item(0, 1).setText("nan")
    shell.preview_button.click()
    assert "finite" in shell.status.text()
    assert not shell.apply_button.isEnabled()
    tab.table.item(0, 1).setText("50")
    tab.table.setCurrentCell(2, 1)
    tab.delete()
    tab.add()
    shell.refresh_button.click()
    assert "Apply or revert your edits" in shell.status.text()
    shell.preview_button.click()
    shell.apply_button.click()
    assert records(studio.a.layers[0]) == [
        (50, 0, 90, "Stem"),
        (0, 80, 0, "Cap"),
        (0, 0, 0, "new guide"),
    ]
    assert records(studio.a.layers[1]) == []
    assert studio.b.layers[0].guidelines[0].centerPoint.x() == 20
    assert [title for title, _ in studio.history] == ["Guide List Editor"]
    tab.add()
    studio.selected.reverse()
    shell.preview_button.click()
    assert not shell.apply_button.isEnabled()
    tab.revert()
    assert "Glyph B" in shell.status.text()


def test_grid_skips_matches_and_refuses_automatic_dependants(studio):
    shell = studio.shell
    shell.tabs.setCurrentIndex(2)
    tab = shell.children[2]
    tab.numbers[2].setValue(1)
    tab.scope.setCurrentIndex(1)
    assert shell.apply_button.isEnabled(), shell.status.text()
    assert [tab.table.item(i, 1).text() for i in (4, 5)] == ["Grid H 1", "Grid V 1"]
    assert [tab.table.item(i, 0).text() for i in range(8)] == [
        "A · Regular",
        "A · Regular",
        "A · Bold",
        "A · Bold",
        "B · Regular",
        "B · Regular",
        "B · Bold",
        "B · Bold",
    ]
    assert tab.table.item(2, 2).text() == "Keep"
    studio.b.layers[1].autoLayer = True
    shell.preview_button.click()
    assert "automatic" in shell.status.text() and not shell.apply_button.isEnabled()
    assert tab.table.item(6, 1).text() == ""
    assert tab.table.item(6, 2).text() == "Automatic layer, skipped"
    studio.b.layers[1].autoLayer = False
    shell.preview_button.click()
    shell.apply_button.click()
    assert records(studio.a.layers[1]) == [
        (0, 0, 0, "Grid H 1"),
        (0, 0, 90, "Grid V 1"),
    ]
    assert records(studio.b.layers[0])[-2:] == records(studio.a.layers[1])
    assert [title for title, _ in studio.history] == ["Grid Generator"]
    assert not shell.apply_button.isEnabled()


def test_clear_matches_name_direction_and_keeps_hints(studio):
    shell = studio.shell
    shell.tabs.setCurrentIndex(3)
    tab = shell.children[3]
    tab.direction.setCurrentIndex(2)
    tab.name.setText("STe")
    shell.apply_button.click()
    assert [title for title, _ in studio.history] == ["Clear Glyph Guides"]
    for glyph in studio.selected:
        assert records(glyph.layers[0]) == [(0, 80, 0, "Cap")]
        assert any(g.isHint for g in glyph.layers[0].guidelines)
    studio.selected.clear()
    shell.refresh_button.click()
    assert "Select glyphs" in shell.status.text() and not shell.apply_button.isEnabled()


def test_perpendicular_selected_nodes_and_component(studio, monkeypatch):
    from fontlabapp.guides.perpendicular import native

    layer = studio.a.layers[0]
    target = NS(layer=layer, glyph=studio.a, package=studio.font)
    snapshot = native.Snapshot(
        ("context", (), False, (), tuple(g.id for g in layer.guidelines)),
        ((1, 0, 0), (2, 20, 0)),
        ((3, 30, 40, 20, 20),),
        (),
        target,
    )
    monkeypatch.setattr(native, "capture", lambda d: snapshot)
    monkeypatch.setattr(native, "require_main_thread", lambda: None)
    shell = studio.shell
    shell.tabs.setCurrentIndex(2)
    tab = shell.children[2]
    tab.kind.setCurrentIndex(1)
    assert tab.table.rowCount() == 3 and not studio.history, shell.status.text()
    layer.isGeometryView = True
    shell.apply_button.click()
    assert not studio.history and "foreground" in shell.status.text()
    layer.isGeometryView = False
    shell.preview_button.click()
    shell.apply_button.click()
    assert records(layer)[-3:] == [(10, 0, 90, ""), (0, 50, 0, ""), (40, 0, 90, "")]
    assert studio.history == [("Perpendicular Guides", [layer, studio.a])]


def test_edit_retains_unmodified_native_precision_and_rejects_unknown_master(studio):
    shell = studio.shell
    layer = studio.a.layers[0]
    layer.guidelines[0].centerPoint = QPointF(12345.6789, 0)
    shell.tabs.setCurrentIndex(1)
    tab = shell.children[1]
    tab.table.item(0, 0).setText("Unknown")
    shell.preview_button.click()
    assert (
        not shell.apply_button.isEnabled() and "Unknown master" in shell.status.text()
    )
    tab.revert()
    tab.table.item(1, 4).setText("Cap height")
    shell.preview_button.click()
    shell.apply_button.click()
    assert glyph_guides(layer)[0].centerPoint.x() == 12345.6789
    assert glyph_guides(layer)[1].name == "Cap height"
    assert missing_help(shell.widget) == []


def test_copy_empty_source_edit_hint_and_layer_counts(studio):
    shell = studio.shell
    copy, edit = shell.children[:2]
    assert shell.widget.width() >= 560
    assert shell.status.text() == "2 layers will change."
    assert copy.mode.y() < copy.table.y()
    studio.selected.pop()
    shell.refresh_button.click()
    assert shell.status.text() == "1 layer will change."
    studio.a.layers[0].removeGuides(True, True)
    shell.refresh_button.click()
    assert shell.status.text() == "Nothing to change."
    assert copy.table.isHidden() and copy.empty.text() == "This master has no guides."
    copy.mode.setCurrentIndex(1)
    assert not copy.table.isHidden() and copy.table.item(0, 1).text() == "Remove"
    shell.tabs.setCurrentIndex(1)
    assert edit.table.isHidden() and "Add guide" in edit.empty.text()
    edit.add_button.click()
    assert not edit.table.isHidden() and edit.table.rowCount() == 1
    edit.delete()
    assert edit.table.isHidden() and not edit.empty.isHidden()


def test_perpendicular_font_selection_explains_required_glyph_selection(
    studio, monkeypatch
):
    from fontlabapp.guides.perpendicular import native

    target = NS(layer=studio.a.layers[0], glyph=studio.a, package=studio.font)
    snapshot = native.Snapshot(((7, "Regular", "font", 3),), (), (), (), target)
    monkeypatch.setattr(native, "capture", lambda d: snapshot)
    monkeypatch.setattr(native, "require_main_thread", lambda: None)
    shell = studio.shell
    shell.tabs.setCurrentIndex(2)
    tab = shell.children[2]
    assert [tab.kind.itemText(i) for i in range(2)] == ["Grid", "Perpendicular guides"]
    tab.kind.setCurrentIndex(1)
    assert (
        shell.status.text()
        == "Open a glyph and select at least two nodes or a component."
    )
    assert not shell.apply_button.isEnabled()
