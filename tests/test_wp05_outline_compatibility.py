# this_file: tests/test_wp05_outline_compatibility.py
"""S17 shares exact readers and write strategies with captured-target shell tabs."""

import importlib
import sys
from types import SimpleNamespace as NS

import pytest
from _outline_fakes import T
from _studio_qt import assert_tabs_fit, replace_text, studio_qt  # noqa: F401
from test_studio_outline_doctor import qt_doctor, font, same_small  # noqa: F401


def test_all_outline_operations_have_help(qt_doctor, monkeypatch):  # noqa: F811
    from fontlabapp.studios.outline_doctor.checks import CHECKS

    for name in ("outline_compatibility", "outline_editing"):
        monkeypatch.delitem(sys.modules, "fontlabapp.fontui." + name, raising=False)
    editing = importlib.import_module("fontlabapp.fontui.outline_editing")
    compatibility = importlib.import_module("fontlabapp.fontui.outline_compatibility")
    operations = (
        *CHECKS,
        *editing.checks("Outline Doctor"),
        *editing.checks("Curve Editor"),
        compatibility._compatible_check(NS()),
    )
    keys = {check.key for check in operations}
    assert not {key for key in keys if not editing.CHECK_HELP.get(key, "").strip()}


@pytest.fixture
def compatibility(qt_doctor, monkeypatch, request):  # noqa: F811 - imported fixture
    for name in ("outline_compatibility", "outline_editing"):
        monkeypatch.delitem(sys.modules, "fontlabapp.fontui." + name, raising=False)
    module = importlib.import_module("fontlabapp.fontui.outline_compatibility")
    package = font(A=same_small)
    if hasattr(request, "param"):
        package.masters = request.param
        package.master = package.masters[0]
        package.add("A", same_small)
    package.id = 7
    for master in package.masters:
        object.__setattr__(package.layer("A", master), "advanceWidth", 600)
        object.__setattr__(package.layer("A", master), "isNull", False)
        package.layer("A", master).shapes[0].transform = T()
    live = [package]
    canvas = qt_doctor.modules.lifecycle.Owned(None)
    canvas.load = lambda *args: None
    canvas.set_overlay = lambda *args: None
    canvas.refresh = lambda: None
    canvas.highlight = lambda **kwargs: None
    shell = module.fontui.show_outline_compatibility(
        package=lambda: live[0],
        selection=lambda: ["A"],
        font=lambda: object(),
        preview=lambda *args: canvas,
    )
    qt_doctor.owned.append(shell)
    return NS(module=module, shell=shell, package=package, live=live)


def test_three_routes_are_real_tabs_and_preview_is_read_only(compatibility):
    app = compatibility
    assert_tabs_fit(app.shell)
    assert [app.shell.tabs.tabText(i) for i in range(app.shell.tabs.count())] == [
        "Contour Order View",
        "Make Compatible",
        "Node Statistics",
    ]
    assert app.shell.about.text()
    order, stats = app.shell.read_tabs
    order.refresh()
    stats.refresh()
    assert order.view.columns and stats.table.rows
    assert not app.package.writes()
    with pytest.raises(ValueError, match="Preview"):
        app.shell.compatible_tab.apply_changes()


def test_read_tabs_reject_replaced_font_and_stale_counts(compatibility, monkeypatch):
    app = compatibility
    stats = app.shell.read_tabs[1]
    stats.refresh()
    monkeypatch.setattr(
        app.module.readers,
        "glyph_counts",
        lambda *args: {"Regular": (1, 2), "Bold": (2, 3)},
    )
    with pytest.raises(ValueError, match="changed"):
        stats.select_flagged()
    app.live[0] = NS(id=999)
    with pytest.raises(ValueError, match="font"):
        stats.refresh()


def test_exact_compatible_conversion_and_staged_discard(compatibility, monkeypatch):
    from test_studio_interpolation_doctor import build_e

    app = compatibility
    app.package.add("E", build_e)
    for master in app.package.masters:
        layer = app.package.layer("E", master)
        object.__setattr__(layer, "advanceWidth", 600)
        object.__setattr__(layer, "isNull", False)
        for shape in layer.shapes:
            shape.transform = T()
    tab = app.shell.compatible_tab
    replace_text(tab.glyphs_field, "E")
    before = app.package.layer("E", "Regular").shapes[0].contours[0].nodesCount
    calls = []

    def history(label, glyphs, mutate, **kwargs):
        calls.append(label)
        mutate()
        return NS(mismatches=kwargs["read_back"]())

    monkeypatch.setattr(app.shell, "history", history)
    tab.preview_changes()
    app.shell.tabs.setCurrentIndex(1)
    app.shell._run_action("refresh")
    assert "Apply or revert" in app.shell.status.text()
    assert tab.apply_changes()
    assert (
        app.package.layer("E", "Regular").shapes[0].contours[0].nodesCount == before + 2
    )
    assert len(calls) == 1 and not tab.ready()
    tab.discard()


def test_statistics_scope_flags_selection_and_row_identity(compatibility, monkeypatch):
    app = compatibility
    tab = app.shell.read_tabs[1]
    counts = {"Regular": (1, 2), "Bold": (2, 3)}
    monkeypatch.setattr(app.module.readers, "glyph_counts", lambda *args: counts.copy())
    monkeypatch.setattr(app.module.readers, "all_names", lambda *args: ["A"])
    selected = []
    monkeypatch.setattr(
        app.module.scripting,
        "select_glyphs",
        lambda names, package_id: selected.append((names, package_id)) or list(names),
    )
    tab.whole.setChecked(True)
    tab.only_flagged.setChecked(True)
    tab.refresh()
    assert tab.select_flagged() == ["A"]
    assert selected == [(["A"], 7)]
    seen = []
    app.shell.preview.load = lambda *args: seen.append(args)
    tab.row_selected("A", "Bold")
    assert seen[-1] == ("A", "Bold")
    counts["Bold"] = (1, 2)
    tab.refresh()
    assert not tab.table.rows
    counts["Bold"] = None
    tab.only_flagged.setChecked(False)
    tab.refresh()
    assert tab.table.rows[-1].values[1:3] == ("auto", "auto")
    app.live[0] = None
    app.shell.tabs.setCurrentIndex(2)  # each tab keeps its own status text
    tab.guard_refresh()
    assert tab.accepted is None and "font" in app.shell.status.text()
    tab.row_selected("A", "Bold")
    assert "changed" in app.shell.status.text()


def test_order_auto_empty_and_master_refusal(compatibility):
    app = compatibility
    tab = app.shell.read_tabs[0]
    app.package.layer("A", "Bold").autoLayer = True
    tab.refresh()
    assert tab.view.columns[-1] == ("Bold (auto)", [])
    tab.glyph.clear()
    tab.refresh()
    assert not tab.table.rows
    app.package.master = "Bold"
    with pytest.raises(ValueError, match="master"):
        tab.refresh()


def test_default_view_requires_read_only_and_missing_font_refuses(
    compatibility, monkeypatch
):
    module = compatibility.module
    seen = []
    monkeypatch.setattr(
        module.fontui,
        "glyph_view",
        lambda *args, **kwargs: seen.append(kwargs) or "view",
    )
    studio = compatibility.shell.compatible_tab.studio
    assert module._preview(compatibility.shell, studio) == "view"
    assert seen == [
        {
            "layer": "Regular",
            "controls": False,
            "read_only": True,
            "label_prefix": "Outline Compatibility",
        }
    ]
    empty = module.show(package=lambda: None)
    assert "Open a font" in empty.status.text()
    empty.close()


def test_failed_construction_retains_cleanup_owner(compatibility, monkeypatch):
    module = compatibility.module
    from fontlabapp.fontui.appshell import AppShell

    close = AppShell.close
    monkeypatch.setattr(
        AppShell,
        "close",
        lambda self: (_ for _ in ()).throw(RuntimeError("disconnect failed")),
    )
    with pytest.raises(Exception) as caught:
        module.show(
            package=lambda: compatibility.package,
            font=lambda: (_ for _ in ()).throw(ValueError("font unavailable")),
        )
    owner = caught.value.owner
    monkeypatch.setattr(AppShell, "close", close)
    owner.close()
    assert owner._close_complete


def test_incomplete_refresh_refuses_results(compatibility, monkeypatch):
    tab = compatibility.shell.read_tabs[1]
    rows, flagged, columns, token = tab.read()
    count = [0]

    def unstable():
        count[0] += 1
        return rows, flagged, columns, (count[0],)

    monkeypatch.setattr(tab, "read", unstable)
    with pytest.raises(ValueError, match="during refresh"):
        tab.refresh()
    assert tab.accepted is None


def test_compatibility_unavailable_selection_recovers_on_refresh(
    compatibility,
    studio_qt,  # noqa: F811
):
    selected = []

    def selection():
        if not selected:
            raise ValueError("Selection unavailable")
        return selected

    canvas = studio_qt.modules.lifecycle.Owned(None)
    canvas.load = lambda *args: None
    shell = compatibility.module.show(
        package=lambda: compatibility.package,
        selection=selection,
        font=lambda: object(),
        preview=lambda *args: canvas,
    )
    studio_qt.owned.append(shell)
    assert shell.status.text() == "Selection unavailable"
    assert all(tab.accepted is None for tab in shell.read_tabs)
    selected.append("A")
    for index, tab in zip((0, 2), shell.read_tabs, strict=True):
        shell.tabs.setCurrentIndex(index)
        shell.refresh_button.click()
        assert tab.table.rows


MASTERS = [
    width + (" " if width and weight == "ExtraBold" else "") + weight
    for width in ("Condensed", "", "Expanded")
    for weight in ("Thin", "Medium", "ExtraBold")
]


@pytest.mark.parametrize("compatibility", [MASTERS], indirect=True)
def test_order_table_shows_nodes_at_open(compatibility):
    tab = compatibility.shell.read_tabs[0]
    table = tab.table.view
    assert len(tab.table.rows) == 18
    assert [tab.table.model.horizontalHeaderItem(i).toolTip() for i in (3, 4)] == [
        "Start X",
        "Start Y",
    ]
    assert table.horizontalHeader().length() <= table.viewport().width()


def test_order_nine_masters_fit_labels_outlines_and_start_nodes(compatibility):
    from PySide6 import QtGui
    from PySide6.QtTest import QTest

    view = compatibility.shell.read_tabs[0].view
    names = MASTERS
    headers, outlines, dots, numbers, tips = [], [], [], [], []

    class Painter(QtGui.QPainter):
        def drawText(self, rect, flags, text):
            (numbers if text.isdigit() else headers).append((rect, text, self.font()))
            super().drawText(rect, flags, text)

        def drawPath(self, path):
            outlines.append((path.boundingRect(), self.pen().color().alpha()))
            super().drawPath(path)

        def drawPolygon(self, polygon):
            tips.append(polygon.boundingRect())
            super().drawPolygon(polygon)

        def drawEllipse(self, center, rx, ry):
            dots.append((center, rx, len(outlines)))
            super().drawEllipse(center, rx, ry)

    points = [(196, 0, True), (950, 1800, True), (1600, 0, True)]
    view.columns = [
        (name, [(0, points, points[0][:2], points[1][:2], "cw")]) for name in names
    ]
    view.setFixedSize(564, 300)
    image = QtGui.QImage(view.size(), QtGui.QImage.Format_ARGB32)
    with Painter(image) as painter:
        view.draw(painter)

    assert len(headers) == len(dots) == len(numbers) == len(names)
    assert any("…" in title for _, title, _ in headers)
    for i, (rect, title, font) in enumerate(headers):
        assert (
            title
            and QtGui.QFontMetrics(font).boundingRect(title).width() <= rect.width()
        )
        assert all(not rect.intersects(prev) for prev, *_ in headers[:i])
        QTest.mouseMove(view, rect.center().toPoint())
        assert names[i] in view.toolTip() and names[i] in view.statusTip()
        center, radius, count = dots[i]
        bounds, alpha = outlines[count - 1]
        assert count and 0 < alpha < 255
        assert bounds.width() > 0.65 * rect.width() and bounds.height() > 75
        assert bounds.top() >= rect.bottom() and bounds.bottom() <= image.height()
        assert (
            abs(center.x() - bounds.left()) < 1
            and abs(center.y() - bounds.bottom()) < 1
        )
        assert 1 < radius < bounds.width() / 10
        assert numbers[i][1] == "1"
        assert not numbers[i][0].intersects(tips[i])

    for start, end in [(0, 2400), (2400, 0)]:
        bar = [
            (start, 500, True),
            (end, 500, True),
            (end, 1000, True),
            (start, 0, True),
        ]
        view.columns = [("Regular", [(0, bar, bar[0][:2], bar[1][:2], "cw")])]
        with Painter(image) as painter:
            view.draw(painter)
        assert not numbers[-1][0].intersects(tips[-1])

    # Without a drawable outline a start node still has to fit in the view.
    view.columns = [
        ("Regular", [(0, [(1300, 900, False)], (1300, 900), (1300, 900), "cw")])
    ]
    with Painter(image) as painter:
        view.draw(painter)
    assert image.rect().contains(dots[-1][0].toPoint())


def test_mismatched_counts_disable_apply_and_name_glyph(compatibility):
    app = compatibility
    app.package.layer("A", "Bold").shapes[0].contours.pop()
    app.shell.tabs.setCurrentIndex(1)
    replace_text(app.shell.compatible_tab.glyphs_field, "A")
    app.shell.preview_button.click()
    status = app.shell.status.text()
    assert (
        "Nothing to change." in status
        and "A" in status
        and "contour counts differ" in status
    )
    assert not app.shell.apply_button.isEnabled()


@pytest.mark.parametrize("flag", ["isLocked", "autoLayer"])
def test_make_compatible_skips_glyph_if_other_master_unwritable(compatibility, flag):
    from test_studio_interpolation_doctor import build_e

    app = compatibility
    app.package.add("E", build_e)
    for master in app.package.masters:
        object.__setattr__(app.package.layer("E", master), "isNull", False)
        app.package.layer("E", master).shapes[0].transform = T()
    object.__setattr__(app.package.layer("E", "Bold"), flag, True)
    tab = app.shell.compatible_tab
    tab.all_masters.setChecked(False)
    replace_text(tab.glyphs_field, "E")
    tab.preview_changes()
    assert not tab.ready() and "E" in tab.studio.status and "Bold" in tab.studio.status


def test_read_tabs_when_shown_then_areas_and_one_refresh(compatibility):
    from fontlabapp.qt.help import missing_help
    from PySide6 import QtWidgets

    shell = compatibility.shell
    order, stats = shell.read_tabs
    for index, tab, blue in (
        (0, order, shell.refresh_button),
        (2, stats, shell.apply_button),
    ):
        shell.tabs.setCurrentIndex(index)
        assert sorted(tab.areas) == ["inputs", "process"]
        assert tab.widget.findChildren(QtWidgets.QPushButton) == []
        assert missing_help(shell.widget) == []
        # Preview did the same as Refresh on these read-only tabs.
        assert not shell.preview_button.isVisibleTo(shell.widget)
        assert shell.refresh_button.isVisibleTo(shell.widget)
        assert blue.isDefault()
    assert order.glyph_name() == "A"
