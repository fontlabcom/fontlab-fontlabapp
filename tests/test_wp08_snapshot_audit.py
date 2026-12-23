# this_file: tests/test_wp08_snapshot_audit.py
"""S60/S61 report windows reuse each original snapshot owner inside the shared shell."""

import importlib
import sys

import pytest

from _studio_qt import studio_qt  # noqa: F401

NAMES = (
    "fontlabapp.fontui.snapshot_audit",
    "fontlabapp.fontui.geometry_audit",
    "fontlabapp.fontui.glyph_row_table",
    "fontlabapp.fontui.open_contours",
    "fontlabapp.fontui.font_revision_comparison",
    "fontlabapp.fontui.master_structure_audit",
)


@pytest.fixture
def audit(studio_qt, monkeypatch):  # noqa: F811
    for name in NAMES:
        monkeypatch.delitem(sys.modules, name, raising=False)
    module = importlib.import_module(NAMES[0])
    yield module, studio_qt
    for shell in tuple(module._HANDLES):
        shell.close()
    for name in NAMES:
        sys.modules.pop(name, None)


def routes(log, fail=False):
    def capture():
        log.append("capture")
        if fail:
            raise ValueError("native changed")
        return ("a", "b")

    return (
        (
            "One",
            "first",
            capture,
            lambda rows: "|".join(rows),
            lambda rows: f"{len(rows)} rows",
        ),
        ("Two", "second", lambda: ("z",), lambda rows: rows[0], lambda rows: "1 row"),
    )


def test_show_when_routes_given_then_one_tab_each_with_rendered_text(audit):
    module, env = audit
    log = []
    shell = module.show_snapshots("Audit", routes(log), "about")
    titles = [shell.tabs.tabText(i) for i in range(shell.tabs.count())]
    assert titles == ["One", "Two"]
    assert shell.about.text() == "about"
    first, second = shell.snapshot_tabs
    assert first.output.toPlainText() == "a|b" and second.output.toPlainText() == "z"
    assert first.output.isReadOnly() and first.report == ("a", "b")
    assert "2 rows" in shell.status.text() or "1 row" in shell.status.text()


def test_refresh_when_capture_fails_then_text_cleared_and_reason_shown(audit):
    module, env = audit
    log = []
    shell = module.show_snapshots("Audit", routes(log, fail=True), "about", only="One")
    (tab,) = shell.snapshot_tabs
    assert tab.output.toPlainText() == "" and tab.report is None
    assert "native changed" in shell.status.text()
    assert log == ["capture"]


def test_show_when_only_unknown_then_refused_without_shell(audit):
    module, env = audit
    with pytest.raises(ValueError, match="Unknown report: Nope"):
        module.show_snapshots("Audit", routes([]), "about", only="Nope")
    assert module._HANDLES == []


def test_show_when_off_main_thread_then_refused(audit, monkeypatch):
    module, env = audit
    monkeypatch.setattr(module, "current_thread", lambda: object())
    with pytest.raises(RuntimeError, match="main UI thread"):
        module.show_snapshots("Audit", routes([]), "about")
    assert module._HANDLES == []


def test_show_when_tab_build_fails_then_shell_closed_and_released(audit):
    module, env = audit
    bad = (
        (
            "Bad",
            "d",
            lambda: 1,
            lambda r: (_ for _ in ()).throw(ValueError("render")),
            str,
        ),
    )
    shell = module.show_snapshots("Audit", bad, "about")
    assert "render" in shell.status.text()
    shell.close()
    assert module._HANDLES == []


def test_show_when_construction_fails_then_cleanup_failure_noted_and_owner_retained(
    audit, monkeypatch
):
    module, env = audit

    def boom(self, spec):
        raise ValueError("tab build")

    monkeypatch.setattr(module.AppShell, "add_tab", boom)
    monkeypatch.setattr(
        module.SnapshotShell,
        "close",
        lambda self: (_ for _ in ()).throw(RuntimeError("stuck")),
    )
    with pytest.raises(ValueError, match="tab build") as raised:
        module.show_snapshots("Audit", routes([]), "about")
    assert any("stuck" in note for note in raised.value.__notes__)
    assert len(module._HANDLES) == 1
    monkeypatch.undo()
    module._HANDLES[0].close()


@pytest.mark.parametrize(
    "mod,titles",
    [
        (
            "geometry_audit",
            [
                "Near misses",
                "SVG paths",
                "Master points",
                "All points",
                "Handles",
                "Open Contours",
            ],
        ),
        (
            "master_structure_audit",
            ["Master Node Compatibility Report", "Why You Not Compatible"],
        ),
    ],
)
def test_routes_when_built_then_original_titles_and_callables(audit, mod, titles):
    module, env = audit
    owner = importlib.import_module(f"fontlabapp.fontui.{mod}")
    table = owner.routes()
    assert [r[0] for r in table] == titles
    assert all(
        callable(r[2]) and callable(r[3]) and callable(r[4]) and r[1] for r in table
    )
    assert table[0][4]([1, 2]).startswith(("2 ", "Checked 2 "))


@pytest.mark.parametrize("mod", ["geometry_audit", "master_structure_audit"])
def test_show_when_called_then_passes_title_routes_and_only(audit, monkeypatch, mod):
    module, env = audit
    owner = importlib.import_module(f"fontlabapp.fontui.{mod}")
    calls = []
    monkeypatch.setattr(
        owner, "show_snapshots", lambda *a, **k: calls.append((a, k)) or "shell"
    )
    assert owner.show(only="X") == "shell"
    (title, table, about), kwargs = calls[0]
    if mod == "geometry_audit":
        assert kwargs.pop("tab_type") is owner.GeometryTab
    assert title in ("Geometry Audit", "Master Structure Audit") and kwargs == dict(
        parent=None, only="X"
    )
    assert "github.com/fontlabcom" in about


def _pairs():
    from fontlabapp.contours.dangerous_offcurves import model as off_model
    from fontlabapp.contours.near_miss import model as near_model, native as near_native
    from fontlabapp.contours.point_counts import native as counts
    from fontlabapp.contours.svg_path import model as svg_model, native as svg_native
    from fontlabapp.masters.layers.compatibility import (
        model as layers_model,
        native as layers_native,
    )
    from fontlabapp.masters.node_report import (
        model as node_model,
        native as node_native,
    )
    from fontlabapp.masters.point_counts import (
        model as master_model,
        native as master_native,
    )

    return {
        "Near misses": (
            near_native.capture,
            near_model.render,
            "Checked 2 selected glyphs, including repeats.",
        ),
        "Handles": (
            None,
            off_model.render,
            "Checked handles throughout the font.",
        ),
        "SVG paths": (
            svg_native.capture,
            svg_model.render,
            "Contours: 2.",
        ),
        "Master points": (
            master_native.capture,
            master_model.render,
            "Master layers: 2.",
        ),
        "All points": (
            counts.capture,
            counts.render,
            "Glyphs counted: 2. Repeated glyphs count separately.",
        ),
        "Master Node Compatibility Report": (
            node_native.capture,
            node_model.render,
            "2 unique selected glyphs. No font changes.",
        ),
        "Why You Not Compatible": (
            layers_native.capture,
            layers_model.render,
            "Snapshot: 2 selected occurrences. Refresh after changes.",
        ),
    }


@pytest.mark.parametrize("mod", ["geometry_audit", "master_structure_audit"])
def test_routes_when_built_then_each_tab_binds_its_own_capture_render_pair_and_status(
    audit, mod
):
    pairs = _pairs()
    owner = importlib.import_module(f"fontlabapp.fontui.{mod}")
    for title, _description, capture, render, status in owner.routes():
        if title == "Open Contours":
            from fontlabapp.contours.open_contours import model

            assert render is model.render and status is model.summary
            continue
        want_capture, want_render, want_status = pairs[title]
        if title == "All points":
            assert render.func is want_render and render.keywords == {
                "glyph_first": True
            }
        else:
            assert render is want_render, title
        if want_capture is not None:  # Handles wraps native.run() in a lambda
            assert capture is want_capture, title
        assert status([1, 2]) == want_status, title


def test_routes_when_dangerous_offcurves_captured_then_native_run_is_called(
    audit, monkeypatch
):
    from fontlabapp.contours.dangerous_offcurves import native

    owner = importlib.import_module("fontlabapp.fontui.geometry_audit")
    monkeypatch.setattr(native, "run", lambda: "ran")
    capture = dict((r[0], r[2]) for r in owner.routes())["Handles"]
    assert capture() == "ran"


def test_geometry_tabs_fit_and_credits_have_separate_lines(audit):
    from _studio_qt import assert_tabs_fit

    _, env = audit
    shell = importlib.import_module("fontlabapp.fontui.geometry_audit").show()
    env.app.processEvents()
    shell.widget.resize(638, 382)  # Geometry Audit in the AnekLatin sweep
    for i, tab in enumerate(shell.snapshot_tabs):
        shell.tabs.setCurrentIndex(i)
        env.app.processEvents()
        # The description is the hint of the empty report, not a line above it.
        assert tab.output.placeholderText(), tab.title
        assert sorted(tab.areas) == ["process"]

    shell.show_about()
    env.app.processEvents()
    assert shell.about.isVisible()
    assert shell.about.height() >= shell.about.heightForWidth(shell.about.width())
    lines = shell.about.text().splitlines()
    names = (
        "Simon Cozens",
        "Alex Slobzheninov",
        "Reza Bohloul",
        "FontLab App contributors",
    )
    assert len({next(line for line in lines if name in line) for name in names}) == 4
    assert_tabs_fit(shell)
    for i, tab in enumerate(shell.snapshot_tabs):
        assert shell.tabs.tabText(i) == tab.title


def test_geometry_tabs_help_selection_and_opening_one_handle_layer(audit, monkeypatch):
    from PySide6.QtTest import QTest
    from fontlabapp.qt.help import missing_help
    from fontlabapp.proof.tabs import named
    from fontlabapp.contours.dangerous_offcurves import model, native
    from fontlabapp.contours.near_miss import native as near
    from fontlabapp.contours.svg_path import native as svg
    from fontlabapp.contours.point_counts import native as counts
    from fontlabapp.masters.point_counts import native as masters

    _, env = audit
    owner = importlib.import_module("fontlabapp.fontui.geometry_audit")
    report = model.Report(((1, 2),), (("A.alt", "Bold"),), 0.05, (42, "Light"))
    calls = []

    def scan():
        calls.append("opened proof")
        return report

    monkeypatch.setattr(native, "run", scan)
    monkeypatch.setattr(
        named, "open_layer_rows", lambda rows, **kw: calls.append((rows, kw))
    )
    monkeypatch.setattr(near, "capture", lambda: calls.append("near") or ())
    monkeypatch.setattr(svg, "capture", lambda: calls.append("svg") or ())
    layer = counts.LayerCount("Bold", counts.Counts(1, 1, 2, 1), "A.alt")
    monkeypatch.setattr(masters, "capture", lambda: calls.append("master") or (layer,))
    monkeypatch.setattr(
        counts,
        "capture",
        lambda: calls.append("all") or (counts.GlyphCount("A.alt", (layer,)),),
    )
    shell = owner.show()
    assert calls == []
    assert shell.tabs.count() == 6 and shell.about.text()
    assert "Refresh" in shell.status.text()
    assert "displayed layer" in shell.snapshot_tabs[0].output.placeholderText()
    for i in range(shell.tabs.count()):
        shell.tabs.setCurrentIndex(i)
        assert missing_help(shell.widget) == []
        if i < 5:
            tab = shell.snapshot_tabs[i]
            assert tab.title in tab.output.statusTip()
            assert shell.status.text() == tab.message
            assert tab.report is None
            shell.refresh_button.click()
    assert calls == ["near", "svg", "master", "all", "opened proof"]
    calls.clear()
    shell.tabs.setCurrentIndex(0)
    assert "Select glyphs" in shell.status.text()
    for tab in shell.snapshot_tabs[2:4]:
        assert tab.output.toPlainText().startswith("A.alt")
    shell.tabs.setCurrentIndex(4)
    env.app.processEvents()
    output = shell.snapshot_tabs[4].output
    QTest.mouseDClick(
        output.viewport(), env.QtCore.Qt.LeftButton, pos=output.cursorRect().center()
    )
    assert calls == [(((("A.alt", "Bold"),),), {"expected_id": 42, "master": "Light"})]

    def refuse(*a, **kwargs):
        raise ValueError("Stale proof")

    monkeypatch.setattr(named, "open_layer_rows", refuse)
    QTest.mouseDClick(
        output.viewport(), env.QtCore.Qt.LeftButton, pos=output.cursorRect().center()
    )
    shell.tabs.setCurrentIndex(0)
    shell.tabs.setCurrentIndex(4)
    assert shell.status.text() == "Stale proof"
    assert "whole font" in shell.refresh_button.statusTip()
    old = owner.show(only="Point Counter (Master Layers)")
    assert old.tabs.tabText(0) == "Master points" and old.tabs.count() == 1
    assert calls[-1] == "master"


def test_geometry_when_scans_refuse_then_each_tab_retains_its_error(audit, monkeypatch):
    from fontlabapp.contours.dangerous_offcurves import native
    from fontlabapp.contours.near_miss import native as near

    def refuse():
        raise ValueError("Unaddressable layer")

    monkeypatch.setattr(near, "capture", lambda: ())
    monkeypatch.setattr(native, "run", refuse)
    owner = importlib.import_module("fontlabapp.fontui.geometry_audit")
    shell = owner.show()
    shell.refresh_button.click()
    shell.tabs.setCurrentIndex(4)
    assert "Refresh" in shell.status.text()
    shell.refresh_button.click()
    shell.tabs.setCurrentIndex(0)
    assert "Select glyphs" in shell.status.text()
    shell.tabs.setCurrentIndex(4)
    assert shell.status.text() == "Unaddressable layer"


def test_geometry_open_contours_selects_only_scanned_font(audit, monkeypatch):
    from fontlabapp.contours.open_contours import model, native

    owner = importlib.import_module("fontlabapp.fontui.geometry_audit")
    report = model.OpenContoursReport(42, 2, (("a", "Bold", 1, 5, 1.2),))
    monkeypatch.setattr(native, "capture", lambda: report)
    monkeypatch.setattr(native.scripting, "current_package", lambda expected: None)
    shell = owner.show(only="Open Contours App")
    (tab,) = shell.snapshot_tabs
    assert tab.table.item(0, 4).text() == "1.2"
    assert "1 open contour" in shell.status.text()
    tab.select_button.click()
    assert "no longer current" in shell.status.text()
    shell.add_page("Other")  # a second tab to leave and return to
    shell.tabs.setCurrentIndex(1)
    shell.tabs.setCurrentIndex(0)
    assert "no longer current" in shell.status.text()
