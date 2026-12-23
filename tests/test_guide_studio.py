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
from PySide6.QtGui import QPainterPath, QTransform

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
            id=next(ids),
            name=name,
            advanceWidth=width,
            shapes=[],
            guidelines=guides,
            autoLayer=False,
            isLocked=False,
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
            id=next(ids),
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
        guidelines=[NS(name="Overshoot"), NS(name="")],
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
            xHeight=500,
            capsHeight=700,
            descender=-200,
            ascender=820 if m == "Bold" else 800,
        ),
    )
    monkeypatch.setitem(sys.modules, "fontlab", native)
    shell = show(parent=None, package=lambda: font)
    studio_qt.owned.append(shell)
    return NS(
        shell=shell,
        history=history,
        a=a,
        b=b,
        font=font,
        selected=selected,
        glyph=glyph,
    )


def test_tabs_help_no_font_or_selection(studio_qt, isolated_studio_modules):  # noqa: F811
    from fontlabapp.studios.guide_studio import show

    shell = show(package=lambda: None)
    studio_qt.owned.append(shell)
    for i, title in enumerate(("Copy", "Edit", "Create", "Clear")):
        shell.tabs.setCurrentIndex(i)
        assert shell.widget.width() >= shell.widget.minimumSizeHint().width()
        assert shell.tabs.tabText(i) == title
        assert missing_help(shell.tabs.widget(i)) == []
        assert not shell.apply_button.isEnabled()
        if i < 4:
            assert "Open a font" in shell.status.text()
    assert shell.about.text()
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
    tab.scope.all_box.setChecked(True)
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


def test_grid_live_outline_frame_and_failed_paint_disarms_apply(studio, monkeypatch):
    outline = QPainterPath()
    outline.addRect(20, 0, 100, 500)
    studio.a.layers[0].shapes.append(
        NS(
            isComponent=False,
            contours=[],
            getContours=list,
            closedPath=outline,
            openedPath=None,
            transform=QTransform(),
        )
    )
    shell = studio.shell
    shell.tabs.setCurrentIndex(2)
    tab = shell.children[2]
    view = tab.grid_preview
    tab.scope.all_box.setChecked(True)
    for field, number in zip(tab.numbers, (11, 80, 3), strict=True):
        field.setValue(number)
    assert view.path.boundingRect() == outline.boundingRect()
    assert view.frame == (-200, 800) and view.advance == 300
    assert len(view.records) == 6 and view.statusTip()
    tab.lines.setCurrentIndex(2)
    assert [r[0] for r in view.records] == [11, 91, 171]
    assert not view.grab().isNull() and not view.paint_error
    assert shell.apply_button.isEnabled()

    def fail(painter):
        raise RuntimeError("grid paint failed")

    monkeypatch.setattr(view, "draw", fail)
    view.grab()
    assert "grid paint failed" in shell.status.text()
    assert view.path is None and not view.records and not shell.apply_button.isEnabled()
    assert not studio.history


def test_grid_invalidates_changed_outline_source_and_refreshes(studio):
    shell = studio.shell
    shell.tabs.setCurrentIndex(2)
    view = shell.children[2].grid_preview
    studio.font.master = "Bold"
    view.grab()
    assert view.path is None and not view.records and not shell.apply_button.isEnabled()
    shell.refresh_button.click()
    assert view.frame == (-200, 820) and view.advance == 600
    studio.selected.clear()
    shell.refresh_button.click()
    assert view.path is None and not shell.apply_button.isEnabled()


def test_grid_rejects_master_switch_between_plan_and_paint(studio, monkeypatch):
    from fontlabapp.guides.rewrite import studio as model

    run = model.run

    def switch(*args):
        plan = run(*args)
        studio.font.master = "Bold"
        return plan

    monkeypatch.setattr(model, "run", switch)
    studio.shell.tabs.setCurrentIndex(2)
    view = studio.shell.children[2].grid_preview
    view.grab()
    assert view.path is None and not studio.shell.apply_button.isEnabled()


@pytest.mark.parametrize("index", [2, 3])
def test_guide_text_waits_for_typing_before_scanning_dependencies(
    studio, monkeypatch, index
):
    from fontlabapp.guides.inspect import model

    shell = studio.shell
    shell.tabs.setCurrentIndex(index)
    tab = shell.children[index]
    if index == 2:
        tab.kind.setCurrentIndex(2)
        field = tab.guide_name
    else:
        field = tab.name
    scans = []
    read = model.dependency_values

    def scan(package):
        scans.append(package.id)
        return read(package)

    monkeypatch.setattr(model, "dependency_values", scan)
    for char in "Stem":
        field.insert(char)
    assert not scans and not shell.apply_button.isEnabled()
    field.editingFinished.emit()
    assert not scans and shell.apply_button.isEnabled()
    field.insert("s")
    assert not shell.apply_button.isEnabled()
    tab.apply()
    assert not studio.history


def test_guide_delayed_preview_does_not_follow_a_font_switch(studio):
    shell = studio.shell
    shell.tabs.setCurrentIndex(3)
    tab = shell.children[3]
    tab.name.setText("Stem")
    studio.font.id += 1
    tab.name.editingFinished.emit()
    assert not shell.apply_button.isEnabled() and not tab.table.rowCount()
    assert "font changed" in shell.status.text()


def test_named_guide_lists_font_guides_and_adds_once_per_target(studio):
    shell = studio.shell
    shell.tabs.setCurrentIndex(2)
    tab = shell.children[2]
    tab.kind.setCurrentIndex(2)
    assert (
        "Overshoot" in tab.font_guides.text() and "(unnamed)" in tab.font_guides.text()
    )
    assert tab.font_guides.isReadOnly() and not tab.grid_preview.isVisible()
    assert (tab.position.minimum(), tab.position.maximum()) == (-5000, 5000)
    tab.guide_name.setText("  ")
    assert not shell.apply_button.isEnabled()
    tab.guide_name.setText("  Crossbar  ")
    tab.position.setValue(432)
    assert tab.table.rowCount() == 2 and float(tab.table.item(0, 4).text()) == 432
    tab.scope.all_box.setChecked(True)
    tab.direction.setCurrentIndex(1)
    assert tab.table.rowCount() == 4 and missing_help(tab.widget) == []
    shell.apply_button.click()
    assert [title for title, _ in studio.history] == ["Font Guides Panel"]
    assert all(
        records(layer)[-1] == (432, 0, 90, "Crossbar")
        for glyph in studio.selected
        for layer in glyph.layers
    )
    assert not shell.apply_button.isEnabled() and tab.table.item(0, 2).text() == "Keep"
    tab.position.setValue(-50)
    studio.selected.clear()
    shell.apply_button.click()
    assert len(studio.history) == 1 and not shell.apply_button.isEnabled()
    assert not tab.font_guides.text()
    shell.refresh_button.click()
    assert "Overshoot" in tab.font_guides.text()


def test_metric_presets_use_each_master_and_guard_against_changed_levels(
    studio, monkeypatch
):
    shell = studio.shell
    shell.tabs.setCurrentIndex(2)
    tab = shell.children[2]
    tab.kind.setCurrentIndex(3)
    assert list(tab.metric_checks) == [
        "Baseline",
        "x-height",
        "Cap height",
        "Ascender",
        "Descender",
    ]
    assert (tab.offset.minimum(), tab.offset.maximum()) == (-2000, 2000)
    assert tab.table.rowCount() == 10 and missing_help(tab.widget) == []
    for box in tab.metric_checks.values():
        box.setChecked(False)
    assert not shell.apply_button.isEnabled()
    for label in ("Baseline", "Ascender"):
        tab.metric_checks[label].setChecked(True)
    tab.offset.setValue(17)
    tab.scope.all_box.setChecked(True)
    with monkeypatch.context() as patch:
        patch.setattr(
            sys.modules["fontlab"],
            "FontMetrics",
            lambda p, m: NS(xHeight=500, capsHeight=700, descender=-200, ascender=900),
        )
        shell.apply_button.click()
        assert not studio.history and not shell.apply_button.isEnabled()
    shell.preview_button.click()
    shell.apply_button.click()
    assert [title for title, _ in studio.history] == ["Metric Reference Lines"]
    for glyph in studio.selected:
        for layer, height in zip(glyph.layers, (817, 837), strict=True):
            assert records(layer)[-2:] == [
                (0, 17, 0, "Baseline"),
                (0, height, 0, "Ascender"),
            ]
    assert not shell.apply_button.isEnabled()


@pytest.mark.parametrize("kind", [0, 2, 3])
def test_create_skips_locked_layers_and_rechecks_after_unlock(studio, kind):
    shell = studio.shell
    layer = studio.a.layers[0]
    original = records(layer)
    layer.isLocked = True
    shell.tabs.setCurrentIndex(2)
    tab = shell.children[2]
    tab.kind.setCurrentIndex(kind)
    if kind == 2:
        tab.guide_name.setText("Bar")
        tab.guide_name.editingFinished.emit()
    assert tab.table.item(0, 2).text() == "Locked layer, skipped"
    layer.isLocked = False
    shell.apply_button.click()
    assert not studio.history and not shell.apply_button.isEnabled()
    layer.isLocked = True
    shell.preview_button.click()
    shell.apply_button.click()
    assert len(studio.history) == 1 and records(layer) == original
    assert len(records(studio.b.layers[0])) > len(original)


def test_grid_skips_matches_and_refuses_automatic_dependants(studio):
    shell = studio.shell
    shell.tabs.setCurrentIndex(2)
    tab = shell.children[2]
    tab.numbers[2].setValue(1)
    tab.scope.all_box.setChecked(True)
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
    tab.name.editingFinished.emit()
    shell.apply_button.click()
    assert [title for title, _ in studio.history] == ["Clear Glyph Guides"]
    for glyph in studio.selected:
        assert records(glyph.layers[0]) == [(0, 80, 0, "Cap")]
        assert any(g.isHint for g in glyph.layers[0].guidelines)
    studio.selected.clear()
    shell.refresh_button.click()
    assert "Select glyphs" in shell.status.text() and not shell.apply_button.isEnabled()


def preview_rewrite(studio, index):
    shell = studio.shell
    shell.tabs.setCurrentIndex(index)
    tab = shell.children[index]
    if index == 1:
        tab.table.item(0, 4).setText("Bar")
    elif index == 3:
        tab.name.setText("Stem")
    shell.preview_button.click()
    assert shell.apply_button.isEnabled(), shell.status.text()
    return studio.a.layers[1 if index == 0 else 0]


@pytest.mark.parametrize("index", [0, 1], ids=["copy", "edit"])
@pytest.mark.parametrize("replaced", ["glyph", "layer"])
def test_rewrite_refuses_replaced_destination(studio, index, replaced):
    studio.shell.children[0].mode.setCurrentIndex(1)
    layer = preview_rewrite(studio, index)
    original = records(layer)
    target = studio.a if replaced == "glyph" else layer
    target.id += 100
    studio.shell.apply_button.click()
    assert not studio.history and records(layer) == original
    assert "Preview again" in studio.shell.status.text()


@pytest.mark.parametrize("all_masters", [False, True])
@pytest.mark.parametrize("lock", [False, True])
def test_edit_ignores_changes_outside_edited_master(studio, all_masters, lock):
    studio.shell.tabs.setCurrentIndex(1)
    if all_masters:
        studio.shell.children[1].scope.all_box.setChecked(True)
    layer = preview_rewrite(studio, 1)
    other = studio.a.layers[1]
    other.id += 100
    other.guidelines[0].name = "Changed"
    other.isLocked = lock
    studio.shell.apply_button.click()
    assert len(studio.history) == 1 and records(layer)[0][-1] == "Bar"
    assert records(other) == [(0, 0, 0, "Changed")]


def test_copy_ignores_changes_on_skipped_destination(studio):
    skipped = studio.b.layers[1]
    skipped.isLocked = True
    layer = preview_rewrite(studio, 0)
    skipped.id += 100
    skipped.guidelines[0].name = "Changed"
    studio.shell.apply_button.click()
    assert len(studio.history) == 1 and len(records(layer)) == 3
    assert records(skipped) == [(0, 0, 0, "Changed")]


def test_edit_reports_missed_reorder_after_notification(studio):
    shell = studio.shell
    shell.tabs.setCurrentIndex(1)
    layer = studio.a.layers[0]
    old = records(layer)
    table = shell.children[1].table
    for row, record in enumerate(reversed(old)):
        for column, value in enumerate(record, 1):
            table.item(row, column).setText(str(value))
    shell.preview_button.click()
    assert shell.apply_button.isEnabled(), shell.status.text()
    layer.appendGuidelines = lambda values: layer.guidelines.extend(reversed(values))
    shell.apply_button.click()
    assert len(studio.history) == 1 and records(layer) == old
    assert "Undo" in shell.status.text() and not shell.apply_button.isEnabled()


@pytest.mark.parametrize("index", [0, 1, 3], ids=["copy", "edit", "clear"])
@pytest.mark.parametrize("failure", ["ignored", "duplicate"])
def test_rewrite_checks_stored_guides_after_notification(studio, index, failure):
    layer = preview_rewrite(studio, index)
    if failure == "ignored":
        layer.appendGuidelines = lambda values: None
    else:

        def duplicate():
            layer.guidelines.append(deepcopy(glyph_guides(layer)[0]))

        sys.modules["fontlab"].UpdateAll = duplicate
    shell = studio.shell
    shell.apply_button.click()
    status = shell.status.text()
    assert f"A · {layer.name}" in status and "Undo" in status
    assert not shell.apply_button.isEnabled() and len(studio.history) == 1


@pytest.mark.parametrize("index", [0, 1, 3], ids=["copy", "edit", "clear"])
def test_rewrite_refuses_new_lock_before_any_write(studio, index):
    layer = preview_rewrite(studio, index)
    before = [records(item) for g in studio.selected for item in g.layers]
    layer.isLocked = True
    studio.shell.apply_button.click()
    assert not studio.history
    assert [records(item) for g in studio.selected for item in g.layers] == before
    assert "Unknown master" not in studio.shell.status.text()


@pytest.mark.parametrize("index", [0, 3], ids=["copy", "clear"])
def test_rewrite_names_locked_layer_and_edits_other_glyph(studio, index):
    master = 1 if index == 0 else 0
    locked = studio.a.layers[master]
    other = studio.b.layers[master]
    initial = records(locked)
    locked.isLocked = True
    preview_rewrite(studio, index)
    table = studio.shell.children[index].table
    assert table.item(0, 0).text() == f"A · {locked.name}"
    assert "Locked" in table.item(0, 1).text()
    studio.shell.apply_button.click()
    assert records(locked) == initial and records(other) != initial
    assert len(studio.history) == 1


def test_edit_skips_locked_master_and_refuses_newly_unlocked_master(studio):
    regular, bold = studio.a.layers
    initial = records(regular)
    regular.isLocked = True
    shell = studio.shell
    shell.tabs.setCurrentIndex(1)
    tab = shell.children[1]
    tab.scope.all_box.setChecked(True)
    assert tab.table.rowCount() == 1 and "Regular" in shell.status.text()
    tab.table.item(0, 4).setText("Bar")
    shell.preview_button.click()
    assert shell.apply_button.isEnabled()
    regular.isLocked = False
    shell.apply_button.click()
    assert not studio.history and records(regular) == initial
    regular.isLocked = True
    shell.preview_button.click()
    shell.apply_button.click()
    assert records(regular) == initial and records(bold)[0][-1] == "Bar"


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
    layer.isLocked = True
    shell.preview_button.click()
    assert (
        not shell.apply_button.isEnabled() and "locked" in shell.status.text().lower()
    )
    layer.isLocked = False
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


def named_bar(studio):
    studio.selected[:] = [studio.a]
    shell = studio.shell
    shell.tabs.setCurrentIndex(2)
    tab = shell.children[2]
    tab.kind.setCurrentIndex(2)
    tab.guide_name.setText("Bar")
    tab.guide_name.editingFinished.emit()
    assert shell.apply_button.isEnabled()
    return tab


@pytest.mark.parametrize("kind", [0, 2, 3])
@pytest.mark.parametrize("failure", ["ignored", "duplicate", "lost existing"])
def test_create_checks_stored_guides_after_notification(studio, kind, failure):
    tab = named_bar(studio)
    tab.kind.setCurrentIndex(kind)
    layer = studio.a.layers[0]
    if failure == "ignored":
        layer.appendGuidelines = lambda values: None
    else:

        def disturb():
            if failure == "duplicate":
                layer.guidelines.append(deepcopy(layer.guidelines[-1]))
            else:
                layer.guidelines.pop(0)

        sys.modules["fontlab"].UpdateAll = disturb
    shell = studio.shell
    shell.apply_button.click()
    status = shell.status.text()
    assert "A" in status and "Regular" in status and "Undo" in status
    assert "Added" not in status and not shell.apply_button.isEnabled()
    assert len(studio.history) == 1
    if failure == "ignored":
        shell.preview_button.click()
        assert shell.apply_button.isEnabled()


def test_create_allows_unrelated_auto_change_but_rejects_new_dependant(studio):
    named_bar(studio)
    bold = studio.b.layers[1]
    bold.autoLayer = True
    studio.shell.apply_button.click()
    assert records(studio.a.layers[0])[-1][-1] == "Bar"
    tab = studio.shell.children[2]
    tab.position.setValue(30)
    assert studio.shell.apply_button.isEnabled()
    bold.shapes.append(NS(isComponent=True, shapeData=NS(componentGlyph="A")))
    studio.shell.apply_button.click()
    assert len(studio.history) == 1
    assert "automatic" in studio.shell.status.text()


def native_selection(studio, monkeypatch, glyphs, select):
    from fontlabapp.guides.inspect import model, sources

    studio.font.fgPackage.glyphs = glyphs
    studio.font.findName = {g.name: g for g in glyphs}.get
    monkeypatch.setitem(sys.modules, "FL", NS(fl=NS(font=glyphs, Selected=select)))
    monkeypatch.setattr(model, "selected_glyphs", sources.selected_glyphs)


def test_create_explains_current_glyph_and_reports_pending_dates(studio, monkeypatch):
    native_selection(studio, monkeypatch, [studio.a, studio.b], lambda index: False)
    native = sys.modules["fontlab"]
    native.CurrentGlyph = lambda: studio.b
    native.flGlyph.updatedFgGlyphs = lambda: (4, 12)
    named_bar(studio)
    shell = studio.shell
    shell.apply_button.click()
    assert records(studio.b.layers[0])[-1][-1] == "Bar"
    assert records(studio.a.layers[0])[-1][-1] == "Cap"
    assert "2 other glyphs" in shell.status.text()
    assert "current glyph" in shell.apply_button.statusTip().lower()


def test_create_grid_paint_and_controls_reuse_selection_and_dependencies(
    studio, monkeypatch
):
    glyphs = [studio.a, studio.b] + [
        NS(name=f"x{k}", layers=[], isNull=False) for k in range(998)
    ]
    selected, finds = [], []
    native_selection(
        studio, monkeypatch, glyphs, lambda k: selected.append(k) or k == 0
    )
    lookup = studio.font.findName
    studio.font.findName = lambda name: finds.append(name) or lookup(name)
    shell = studio.shell
    shell.tabs.setCurrentIndex(2)
    tab = shell.children[2]
    tab.preview()
    selected.clear()
    finds.clear()
    for _ in range(3):
        tab.grid_preview.grab()
    assert not selected and set(finds) <= {"A"}
    tab.numbers[1].setValue(87)
    assert not selected and set(finds) <= {"A"}
    tab.kind.setCurrentIndex(2)
    assert not selected
    selected.clear()
    finds.clear()
    for c in "Bar":
        tab.guide_name.insert(c)
    tab.guide_name.editingFinished.emit()
    tab.position.setValue(75)
    assert not selected and not finds
    shell.preview_button.click()
    assert len(selected) == 1000 and "x997" in finds
    sys.modules["FL"].fl.Selected = lambda k: k == 1
    shell.apply_button.click()
    assert not studio.history and not shell.apply_button.isEnabled()
    shell.preview_button.click()
    assert tab.table.item(0, 0).text() == "B · Regular"


def test_create_limits_display_but_rechecks_and_writes_hidden_rows(studio, monkeypatch):
    glyphs = [studio.a, studio.b] + [studio.glyph(f"x{k}") for k in range(49)]
    native_selection(studio, monkeypatch, glyphs, lambda k: k < 51)
    shell = studio.shell
    shell.tabs.setCurrentIndex(2)
    tab = shell.children[2]
    tab.kind.setCurrentIndex(3)
    tab.scope.all_box.setChecked(True)
    assert tab.table.rowCount() == 500
    assert "500 of 510" in shell.status.text() and "510 eligible" in shell.status.text()
    last = glyphs[-1].layers[1]
    last.isLocked = True
    shell.apply_button.click()
    assert not studio.history
    last.isLocked = False
    shell.preview_button.click()
    shell.apply_button.click()
    assert len(studio.history) == 1 and len(records(last)) == 6
    assert "Added 510 guides on 102 layers" in shell.status.text()
    assert "0 eligible" in shell.status.text()


def test_edit_keeps_all_editable_rows(studio):
    layer = studio.a.layers[0]
    layer.guidelines.extend(deepcopy(layer.guidelines[0]) for _ in range(500))
    studio.shell.tabs.setCurrentIndex(1)
    assert studio.shell.children[1].table.rowCount() == 502


def test_create_invalidates_selection_on_return_to_window(studio):
    from PySide6.QtCore import QCoreApplication, QEvent

    tab = named_bar(studio)
    shell = studio.shell
    QCoreApplication.sendEvent(shell.widget, QEvent(QEvent.WindowActivate))
    assert shell.apply_button.isEnabled()
    studio.selected[:] = [studio.b]
    QCoreApplication.sendEvent(shell.widget, QEvent(QEvent.WindowActivate))
    assert not shell.apply_button.isEnabled() and not tab.table.rowCount()
    shell.preview_button.click()
    assert tab.table.item(0, 0).text() == "B · Regular"
    shell.apply_button.click()
    assert records(studio.b.layers[0])[-1][-1] == "Bar"


def test_clear_rejects_subpixel_change_to_removed_guide(studio):
    shell = studio.shell
    shell.tabs.setCurrentIndex(3)
    studio.a.layers[0].guidelines[0].centerPoint = QPointF(20.001, 0)
    shell.apply_button.click()
    assert not studio.history
    shell.preview_button.click()
    shell.apply_button.click()
    assert len(studio.history) == 1


@pytest.mark.parametrize("index", [0, 1])
def test_copy_and_edit_ignore_unrelated_auto_changes(studio, index):
    studio.selected[:] = [studio.a]
    shell = studio.shell
    shell.tabs.setCurrentIndex(index)
    if index == 1:
        shell.children[1].table.item(0, 4).setText("Bar")
    shell.preview_button.click()
    assert shell.apply_button.isEnabled()
    studio.b.layers[1].autoLayer = True
    shell.apply_button.click()
    assert len(studio.history) == 1


def test_tabs_when_shown_then_fly_areas_and_edit_actions_in_bar(studio):
    shell = studio.shell
    for index, tab in enumerate(shell.children[:4]):
        shell.tabs.setCurrentIndex(index)
        assert {"inputs", "process"} <= set(tab.areas)
        assert tab.names_caption.text() == f"Selected glyphs ({tab.names_list.count()})"
        assert tab.names_list.count() == 2
    edit = shell.children[1]
    shell.tabs.setCurrentIndex(1)
    assert edit.bar_buttons == (edit.revert_button,)
    assert not edit.revert_button.isHidden()
    assert edit.widget.isAncestorOf(edit.add_button), "+ stays with the table"
    shell.tabs.setCurrentIndex(0)
    assert edit.revert_button.isHidden()


def test_master_choice_when_changed_then_the_plan_follows(studio):
    shell = studio.shell
    shell.tabs.setCurrentIndex(3)
    tab = shell.children[3]
    assert tab.scope.names() == [tab.scope.current()]
    before = tab.accepted
    tab.scope.all_box.setChecked(True)
    assert len(tab.scope.names()) > 1
    assert tab.accepted != before, "the accepted plan is for the new masters"
