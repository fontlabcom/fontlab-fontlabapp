# this_file: tests/test_wp05_derived_outline.py
"""WP05 derived tabs retain algorithms while sharing a read-only glyph preview."""

import importlib
from types import SimpleNamespace as NS

import pytest
from _studio_qt import assert_tabs_fit
import test_studio_derived_glyphs as fixtures

opened = fixtures.opened
fresh_studios = fixtures.fresh_studios
studio_qt = fixtures.studio_qt


def test_effect_tabs_preview_and_stale_refusal(opened, monkeypatch):
    app = opened()
    tabs = importlib.import_module("fontlabapp.studios.derived_glyphs.effects")
    for mode, values in [("shadow", (40, -40)), ("effect", (30,))]:
        module = importlib.import_module("fontlabapp.studios.derived_glyphs." + mode)
        row = NS(
            glyph=NS(name="A"),
            master="Regular",
            layer=NS(version=1),
            contours=2,
            note="",
        )
        writes = []
        monkeypatch.setattr(module, "survey", lambda *args, row=row: [row])
        monkeypatch.setattr(tabs, "snapshot", lambda layer: layer.version)
        monkeypatch.setattr(
            module,
            "add_shadows" if mode == "shadow" else "outline",
            lambda *args, writes=writes: (
                writes.append(args) or {"layers": 1, "glyphs": 1}
            ),
        )
        panel = tabs.EffectsPanel(app.tool, mode)
        panel.refresh()
        assert panel.grid.rows[0].glyph_name == "A"
        assert panel.settings() == values
        panel.scope.setCurrentIndex(1)
        assert panel.plan(app.pkg, None) == [row]
        row.layer.version = 2
        assert not panel.apply()
        assert not writes
        panel.refresh()
        assert panel.apply()
        assert writes[-1][0] == [row]
        row.note = "locked"
        panel.refresh()
        assert not panel.apply_button.isEnabled()
        assert panel.cells(row)[2][-1] == "locked"
        row.layer = None
        assert panel.plan_key(app.pkg, [row])
        assert panel.row_name(row) == "A"
        assert panel.preview_names(row) == []
        assert panel.result_text({"layers": 0, "glyphs": 0}) == "Nothing changed"
        assert (
            panel.result_text({"layers": 1, "glyphs": 2})
            == "Changed 1 layer in 2 glyphs"
        )
    with pytest.raises(ValueError, match="Unknown"):
        tabs.EffectsPanel(app.tool, "bad")


def test_backend_bridge_known_and_unknown(monkeypatch):
    bridge = importlib.import_module("fontlabapp.fontui.outline_generators")
    calls = []
    monkeypatch.setattr(
        bridge, "import_module", lambda name: calls.append(name) or name
    )
    services = bridge.backends()
    for name, target in bridge.MODULES.items():
        assert getattr(services, name) == target
    with pytest.raises(AttributeError):
        _ = services.unknown
    assert calls == list(bridge.MODULES.values())


def test_outline_shell_actions_preview_and_cleanup(opened, monkeypatch):
    app = opened()
    module = importlib.import_module("fontlabapp.studios.derived_glyphs.outline")
    import fontlabapp.fontui as fontui  # noqa: PLR0402 - avoid native parent fallback
    from PySide6.QtWidgets import QWidget

    monkeypatch.setattr(module, "snapshot", lambda layer: layer.advanceWidth)
    preview = QWidget()
    seen = []
    preview.load = lambda *args: seen.append(args)
    monkeypatch.setattr(
        module,
        "EffectsPanel",
        lambda tool, mode: app.panels["Small caps"].__class__(tool),
    )
    shell = module.show(
        package=lambda: app.pkg,
        font=lambda: "font",
        preview=lambda shell, tool: preview,
    )
    studio_qt_fixture = app.shell
    try:
        assert shell.preview_kind == "tglyph"
        assert [
            shell.tabs.tabText(i).replace("&&", "&") for i in range(shell.tabs.count())
        ] == [
            *module.TITLES,
            "About",
        ]
        panel = shell.derived_glyphs_tool.views[0].__self__
        panel.row_chosen("H", "Bold")
        assert seen[-1] == ("H", "Bold")
        panel.row_chosen("missing", "Regular")
        assert len(seen) == 1
        assert len(shell._actions) == 5
        shell.tabs.setCurrentIndex(module.TITLES.index("Placeholders"))
        shell._run_action("refresh")
        shell._run_action("preview")
        shell.tabs.setCurrentIndex(module.TITLES.index("Copies"))
        caps = shell.derived_glyphs_tool.views[3].__self__
        shell._run_action("apply")
        caps.apply_button.click()
        assert not app.writes
        caps.x_scale.setValue(80)
        shell._run_action("refresh")
        assert "discard" in shell.status.text().lower()
        shell._run_action("preview")
        caps.x_scale.setValue(81)
        shell._run_action("apply")
        assert not app.writes
        shell._run_action("preview")
        from copy import copy

        glyph = app.pkg.findName("H")
        original_layer = glyph._layers["Regular"]
        glyph._layers["Regular"] = copy(original_layer)
        shell._run_action("apply")
        assert not app.writes, "same-width replacement layer needs a new Preview"
        glyph._layers["Regular"] = original_layer
        shell._run_action("preview")
        shell._run_action("apply")
        assert app.writes
        count = len(app.writes)
        shell._run_action("apply")
        assert len(app.writes) == count
        app.pkg.master = "Bold"
        caps.row_chosen("H")
        assert seen[-1] == ("H", "Regular")
        previous = app.pkg
        app.pkg = NS(id=999)
        shell._run_action("preview")
        assert "font changed" in shell.status.text().lower()
        assert caps.package is previous
        app.pkg = previous

        monkeypatch.setattr(
            fontui, "glyph_view", lambda *args, **kw: seen.append(kw) or preview
        )
        assert (
            module.glyph_preview(shell, NS(font=lambda: None, current="Regular"))
            is None
        )
        assert (
            module.glyph_preview(shell, NS(font=lambda: "font", current="Regular"))
            is preview
        )
        assert seen[-1]["read_only"] is True
    finally:
        shell.close()
    assert not studio_qt_fixture.closed


def test_outline_shell_closes_on_failure(studio_qt, monkeypatch):
    import fontlabapp.fontui as fontui  # noqa: PLR0402 - avoid native parent fallback

    module = importlib.import_module("fontlabapp.studios.derived_glyphs.outline")
    closed = []
    monkeypatch.setattr(
        fontui,
        "app_shell",
        lambda *a, **kw: NS(
            close=lambda: closed.append(True),
            package=lambda: None,
            set_status=lambda text: None,
        ),
    )

    def fail(*args):
        raise RuntimeError("preview failed")

    with pytest.raises(RuntimeError, match="preview failed"):
        module.show(package=lambda: None, font=lambda: None, preview=fail)
    assert closed == [True]


def test_outline_all_modes_have_help_and_guarded_component_writes(opened, monkeypatch):
    from fontlabapp.qt.help import missing_help
    from PySide6.QtWidgets import QComboBox

    app = opened(catalog_rows=fixtures.CATALOG)
    module = importlib.import_module("fontlabapp.studios.derived_glyphs.outline")
    monkeypatch.setattr(module, "snapshot", lambda layer: layer.advanceWidth)
    shell = module.show(
        package=lambda: app.pkg, font=lambda: "font", preview=lambda *_: None
    )
    try:
        assert shell.tabs.count() == 6
        assert_tabs_fit(shell)
        for index in range(shell.tabs.count()):
            shell.tabs.setCurrentIndex(index)
            assert missing_help(shell.widget) == []
        shell.tabs.setCurrentIndex(module.TITLES.index("Copies"))
        choice = shell.tabs.currentWidget().findChild(QComboBox, "Task")
        for index in range(choice.count()):
            choice.setCurrentIndex(index)
            assert missing_help(shell.widget) == []
        choice.setCurrentIndex(0)
        shell._run_action("preview")
        assert shell.apply_button.isEnabled()
        choice.setCurrentIndex(1)
        assert not shell.apply_button.isEnabled()
        choice.setCurrentIndex(0)
        assert shell.apply_button.isEnabled()
        shell.tabs.setCurrentIndex(module.TITLES.index("Effects"))
        effect = shell.tabs.currentWidget().findChild(QComboBox, "Task")
        effect.setCurrentIndex(1)
        assert shell.apply_button.text() == "Outline"
        shell.tabs.setCurrentIndex(module.TITLES.index("Default figures"))
        default = next(
            v.__self__
            for v in shell.derived_glyphs_tool.views
            if hasattr(v.__self__, "replace_contours")
        )
        assert default.check_button.isHidden()
        app.pkg.layer("zero", "Bold").isLocked = True
        shell.refresh_button.click()
        assert "locked" in default.rows[0].note
        app.pkg.layer("zero", "Bold").isLocked = False
        shell.refresh_button.click()
        assert not default.rows[0].note
        shell._run_action("preview")
        assert shell.apply_button.isEnabled()
        default.replace_contours.setChecked(True)
        assert not shell.apply_button.isEnabled()
        shell._run_action("preview")
        new_digit = app.pkg.add(
            "two", {master: fixtures.t14.outline() for master in fixtures.MASTERS}
        )
        shell._run_action("apply")
        assert not app.writes, "A new default digit must not lose its drawing"
        assert new_digit.findLayer("Bold").shapes
        del app.pkg.glyphs["two"]
        shell._run_action("preview")
        app.pkg.layer("one", "Regular").shapes[0] = fixtures.t14.Shape(app.pkg)
        shell._run_action("apply")
        assert not app.writes, "Replaced drawings need a fresh preview"
        shell._run_action("preview")
        shell._run_action("apply")
        assert app.writes[0][0] == "create"
        shell.tabs.setCurrentIndex(module.TITLES.index("Unicase"))
        shell._run_action("preview")
        assert shell.apply_button.isEnabled()
        unicase = importlib.import_module("fontlabapp.studios.derived_glyphs.unicase")
        writes = len(app.writes)
        monkeypatch.setattr(unicase, "confirm", lambda *_: False)
        shell._run_action("apply")
        assert len(app.writes) == writes
        assert shell.apply_button.isEnabled()
        monkeypatch.setattr(unicase, "confirm", lambda *_: True)
        shell._run_action("apply")
        assert app.writes[-1][1] == "Derived Glyphs: make unicase 2 glyphs"
    finally:
        shell.close()


@pytest.mark.parametrize("route", ["app", "outline"])
def test_unreadable_selection_opens_and_recovers(opened, monkeypatch, studio_qt, route):
    app = opened()
    module = importlib.import_module("fontlabapp.studios.derived_glyphs." + route)

    def unavailable(self):
        raise ValueError("Selection unavailable")

    monkeypatch.setattr(module.Tool, "selected_names", unavailable)
    shell = module.show(
        package=lambda: app.pkg,
        font=lambda: "font",
        preview=lambda shell, tool: fixtures.preview_widget(),
    )
    studio_qt.owned.append(shell)
    task = next(
        view.__self__
        for view in shell.derived_glyphs_tool.views
        if view.__self__.SELECTION
    )
    assert "Selection unavailable" in task.subtitle.text()
    assert not task.grid.rows and not task.apply_button.isEnabled()
    monkeypatch.setattr(module.Tool, "selected_names", lambda self: ["A"])
    task.refresh()
    assert task.names == ["A"] and task.key is not None
    fixtures.unchanged(app)
