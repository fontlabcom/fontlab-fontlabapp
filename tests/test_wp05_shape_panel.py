# this_file: tests/test_wp05_shape_panel.py
"""Hosted shape routes reuse the original planner and editor contracts."""

import importlib
from dataclasses import replace
from types import SimpleNamespace as NS

import pytest
import test_studio_derived_glyphs as fixtures
from _studio_qt import assert_tabs_fit

opened = fixtures.opened
fresh_studios = fixtures.fresh_studios
studio_qt = fixtures.studio_qt


def test_generator_accepts_only_reviewed_plan(opened, monkeypatch):
    app = opened()
    mod = importlib.import_module("fontlabapp.studios.shape_generators.panel")
    plans, writes = [], []

    def collect(glyphs, masters, planner, facts, **options):
        plans.append((tuple(masters), options))
        return NS(
            rows=[
                (
                    "A · Regular",
                    NS(name="contour", old="ribbon", new="7 strips", problem=""),
                )
            ],
            work=[
                (
                    NS(name="A"),
                    NS(metricsLeft="=H"),
                    [
                        (
                            None,
                            NS(nodes=lambda: [NS(x=0), NS(x=100)]),
                            [[(0, 0, True), (90, 0, True)]],
                            0,
                        )
                    ],
                )
            ],
            problems=[],
            edits=1,
        )

    monkeypatch.setattr(mod, "snapshot", lambda layer: layer.advanceWidth)
    monkeypatch.setattr(
        mod,
        "services",
        NS(
            writer=NS(
                collect=collect,
                apply_work=lambda *a, **kw: (
                    writes.append((a, kw))
                    or {
                        "edits": 1,
                        "layers": 1,
                        "pending_note": "queued",
                        "linked": {"A": ("=H",)},
                    }
                ),
                COMPATIBLE_LABEL="compatible",
                BASES_LABEL="bases",
            ),
            history=NS(scan_auto_facts=lambda package: None),
        ),
    )
    fake = NS(
        TITLE="Comb",
        ToolPanel=NS(
            planner=lambda state: ("planner", state.strips.value),
            editor=lambda state: "editor",
        ),
    )
    monkeypatch.setattr(mod, "import_module", lambda name: fake)
    panel = mod.GeneratorPanel(app.tool, "comb")
    panel.refresh()
    assert not panel.ready()
    assert panel.grid.model.index(0, 1).data() == "Regular"
    panel.preview_plan()
    assert panel.ready()
    assert "Linked sidebearings stay as they are: A." in app.tool.status
    panel.controls[0].setValue(8)
    assert not panel.ready()
    panel.preview_plan()
    scans = len(plans)
    assert panel.ready() and len(plans) == scans, "a click must not scan the font"
    layer = app.pkg.layer("A", "Regular")
    width, layer.advanceWidth = layer.advanceWidth, 123
    with pytest.raises(ValueError, match="glyphs or settings changed"):
        panel.apply()
    assert not writes and not panel.ready()
    assert panel.key[2][0][3] == 123, "the list shows the glyph as it is now"
    assert not panel.dirty(), "Refresh must work after a refused Apply"
    layer.advanceWidth = width
    panel.preview_plan()
    scans = len(plans)
    monkeypatch.setattr(panel, "discard", lambda: None)
    panel.apply()
    assert len(plans) == scans + 1, "Apply checks the live font once"
    assert len(writes) == 1 and writes[0][0][1] == "Comb"
    assert not panel.ready()
    assert "queued" in app.tool.status
    assert "A keeps its linked sidebearings (=H)." in app.tool.status
    assert app.shell.status.toolTip() == "A"


def test_generator_modes_refusals_and_row_identity(opened, monkeypatch):
    import pytest

    app = opened()
    mod = importlib.import_module("fontlabapp.studios.shape_generators.panel")
    state = NS(problems=[], work=[1], edits=1)

    def collect(*args, **kwargs):
        return NS(
            rows=[("A · Bold", NS(name="shape", old="", new="new", problem=""))],
            work=state.work,
            problems=state.problems,
            edits=state.edits,
        )

    monkeypatch.setattr(mod, "snapshot", lambda layer: layer.advanceWidth)
    monkeypatch.setattr(
        mod,
        "services",
        NS(
            writer=NS(
                collect=collect,
                apply_work=lambda *a, **k: {"edits": 1, "layers": 1},
                COMPATIBLE_LABEL="compatible",
                BASES_LABEL="bases",
            ),
            history=NS(scan_auto_facts=lambda package: None),
        ),
    )
    source = NS(planner=lambda state: state, editor=lambda state: None)
    monkeypatch.setattr(
        mod,
        "import_module",
        lambda name: NS(TITLE=name, ToolPanel=source, panel_type=lambda: source),
    )
    for mode in ("sandblast", "sansomatic"):
        panel = mod.GeneratorPanel(app.tool, mode)
        panel.refresh()
        assert not panel.dirty()
        assert panel.planner_state()
        panel.controls[0].setValue(90)
        assert panel.dirty()
        panel.discard()
        panel.reselect()
        calls = []
        app.tool.preview = NS(load=lambda *args, calls=calls: calls.append(args))
        panel.chosen("A", "Bold")
        assert calls == [("A", "Bold")]
        app.tool.preview = None
        panel.chosen("A", "Bold")
        state.problems = ["locked"]
        with pytest.raises(ValueError, match="locked"):
            panel.preview_plan()
        state.problems = []
        state.work = []
        with pytest.raises(ValueError, match="Nothing"):
            panel.preview_plan()
        state.work = [1]
        with pytest.raises(ValueError, match="glyphs or settings changed"):
            panel.apply()
        panel.preview_plan()
        panel.master_input.all_box.setChecked(False)
        assert not panel.ready()
        panel.preview_plan()
        panel.apply()
        original = app.active.package
        app.active.package = None
        with pytest.raises(ValueError, match="Open a font"):
            panel.capture()
        app.active.package = original
        panel.names = ["absent"]
        with pytest.raises(ValueError, match="Selected glyphs"):
            panel.capture()


def test_medial_tab_reuses_original_routes(opened, monkeypatch):
    app = opened()
    model = importlib.import_module("fontlabapp.studios.shape_generators.myanmar")
    row = NS(source="A", target="ra.alt", note="", rebuild=(), layers=())
    calls = []
    source = NS(
        survey=lambda state, package, facts, consent: (
            calls.append((state.names, state.group_count.value, consent)) or [row]
        ),
        cells=lambda state, record: [record.target, "Regular: +10", "bounds"],
    )
    monkeypatch.setattr(model, "panel_type", lambda: source)
    monkeypatch.setattr(model, "prepare", lambda rows: ["prepared"])
    monkeypatch.setattr(
        model, "preview_key", lambda rows: tuple(record.target for record in rows)
    )
    module = importlib.import_module("fontlabapp.studios.shape_generators.medial")
    panel = module.MedialPanel(app.tool)
    panel.refresh()
    assert calls[-1] == (app.selection, 5, False)
    assert panel.jobs(panel.rows) == ["prepared"]
    key = panel.plan_key(app.pkg, panel.rows)
    assert key[:3] == (app.pkg.id, 5, ("ra.alt",))
    app.pkg.layer("A", "Bold").anchors = [NS(name="top", point=fixtures.qt().QtCore.QPointF(5, 6))]
    assert panel.plan_key(app.pkg, panel.rows) != key
    assert panel.cells(row) == ("A", "Regular", ("ra.alt", "Regular: +10", "bounds"))
    panel.names = []
    panel.refresh()
    assert calls[-1][0] == []


def test_angular_preview_never_writes_and_process_restore_are_explicit(opened):
    import pytest
    from test_angularizzle_session import OwnedBackend, layer

    app = opened()
    viewed = []
    app.tool.preview = NS(refresh=lambda: None, load=lambda *args: viewed.append(args))
    module = importlib.import_module("fontlabapp.studios.shape_generators.angular")
    backend = OwnedBackend((layer(),))
    backend.source = replace(backend.source, inputs=(layer(size=200),))
    backend._bound = {
        "A": NS(glyph_name="A", layer=NS(name="Regular", metricsLeft="=H"))
    }
    backend.linked = {"A": ("=H",)}
    panel = module.AngularPanel(app.tool, backend=backend, preferences={})
    try:
        assert viewed == [("A", "Regular")]
        assert not panel.ready() and not panel.dirty()
        with pytest.raises(ValueError, match="Preview"):
            panel.apply()
        panel.preview_plan()
        assert not any(call[0] == "apply" for call in backend.calls)
        assert "Linked sidebearings stay as they are: A." in app.tool.status
        assert panel.ready() and panel.dirty()
        panel.plane.setText("40")
        assert not panel.ready()
        panel.preview_plan()
        panel.apply()
        assert ("apply", False) in backend.calls
        assert "A keeps its linked sidebearings (=H)." in app.tool.status
        assert app.shell.status.toolTip() == "A"
        panel.preview_plan()
        assert "Linked sidebearings" not in app.tool.status
        assert not app.shell.status.toolTip()
        panel.discard_button.click()
        assert not panel.dirty()
        panel.cancel()
        assert ("apply", True) in backend.calls
        with pytest.raises(ValueError, match="finished"):
            panel.preview_plan()
        panel.run(lambda: (_ for _ in ()).throw(ValueError("kept")))
        assert app.tool.status == "kept"
    finally:
        panel.close()


def test_angular_table_replaces_preview_counts_on_process_and_restore(opened):
    from test_angularizzle_session import OwnedBackend, layer

    app = opened()
    app.tool.preview = None
    module = importlib.import_module("fontlabapp.studios.shape_generators.angular")
    backend = OwnedBackend((layer(),))
    backend.source = replace(backend.source, inputs=(replace(layer(), paths=()),))
    panel = module.AngularPanel(app.tool, backend=backend, preferences={})
    try:
        panel.preview_plan()
        panel.apply()
        panel.discard()
        assert str(panel.grid.model.index(0, 3).data()) == "0"
        panel.cancel()
        assert str(panel.grid.model.index(0, 3).data()) == "1"
    finally:
        panel.close()


def test_angular_settings_and_partial_owner_cleanup(opened, monkeypatch):
    from test_angularizzle_session import OwnedBackend, layer

    app = opened()
    app.tool.preview = NS(refresh=lambda: None)
    module = importlib.import_module("fontlabapp.studios.shape_generators.angular")
    prefs = module.services.angular_settings
    calls = []
    monkeypatch.setattr(prefs, "native_preferences", lambda qt: ("settings", {}))
    monkeypatch.setattr(prefs, "persist", lambda *args, calls=calls: calls.append(args))
    panel = module.AngularPanel(app.tool, backend=OwnedBackend((layer(),)))
    panel.preview_plan()
    panel.apply()
    assert calls[0][-1] == (prefs.PLANE, prefs.CHECK)
    panel.run(panel.discard)
    panel.close()
    partial = module.AngularPanel.__new__(module.AngularPanel)
    module.FlyPage.__init__(partial, app.shell.widget)
    partial.close()


def test_shape_shell_captures_font_and_closes_failed_assembly(studio_qt, monkeypatch):
    import fontlabapp.fontui as fontui  # noqa: PLR0402 - avoid native parent fallback
    import pytest
    from fontlabapp.studios import TabSpec
    from PySide6.QtWidgets import QWidget

    module = importlib.import_module("fontlabapp.studios.shape_generators.app")
    state = NS(package=NS(id=1, master="Regular", masters=["Regular"]), failure=False)
    Owned = studio_qt.modules.lifecycle.Owned

    class Angular(Owned):
        def __init__(self, tool, **kwargs):
            super().__init__(tool.shell.widget)
            if state.failure:
                raise RuntimeError("angular failed")

    monkeypatch.setattr(module, "AngularPanel", Angular)
    monkeypatch.setattr(
        module,
        "GeneratorPanel",
        lambda tool, mode: NS(widget=QWidget(), reload_view=lambda: None),
    )
    monkeypatch.setattr(module, "MedialPanel", lambda tool: NS(widget=QWidget()))
    monkeypatch.setattr(
        module,
        "bind",
        lambda shell, tool, panel, title: shell.add_tab(
            TabSpec(title, lambda owner: panel.widget)
        ),
    )
    previews = []
    monkeypatch.setattr(
        fontui,
        "glyph_view",
        lambda *args, **kwargs: previews.append(kwargs) or QWidget(),
    )
    shell = module.show(
        package=lambda: state.package, font=lambda: "font", preferences={}
    )
    try:
        assert shell.tabs.count() == 5 and shell.about.text()
        assert previews[-1]["read_only"]
        state.package = NS(id=2)
        with pytest.raises(ValueError, match="font changed"):
            shell.package()
    finally:
        shell.close()
    state.package = None
    empty = module.show(package=lambda: None, font=lambda: None, preferences={})
    empty.close()
    supplied = module.show(
        package=lambda: None,
        font=lambda: None,
        preview=lambda *args: QWidget(),
        preferences={},
    )
    supplied.close()
    state.failure = True
    with pytest.raises(RuntimeError, match="angular failed"):
        module.show(package=lambda: None, font=lambda: None, preferences={})


@pytest.mark.parametrize("selection", ("valid", "stale", "unreadable"))
def test_shape_window_help_and_selection(opened, monkeypatch, studio_qt, selection):
    from fontlabapp.qt.help import missing_help
    from test_angularizzle_session import OwnedBackend, layer
    from fontlabapp.studios.shape_generators import app, panel, myanmar

    fixture = opened(selection=("A",))
    backend = OwnedBackend((layer(),))
    backend._bound = {"A": NS(glyph_name="A", layer=NS(name="Regular"))}
    monkeypatch.setattr(panel, "snapshot", lambda layer: layer.advanceWidth)
    source = NS(planner=lambda state: state)
    monkeypatch.setattr(
        panel,
        "import_module",
        lambda name: NS(ToolPanel=source, panel_type=lambda: source),
    )
    monkeypatch.setattr(
        panel.services.writer,
        "collect",
        lambda *a, **k: NS(rows=[], edits=0, problems=[], work=[]),
    )
    monkeypatch.setattr(myanmar, "panel_type", lambda: NS(survey=lambda *a: []))
    if selection == "stale":
        fixture.selection[:] = ["missing"]
    elif selection == "unreadable":

        def unavailable(self):
            raise ValueError("Selection unavailable")

        monkeypatch.setattr(app.Tool, "selected_names", unavailable)
    shell = app.show(
        package=lambda: fixture.pkg,
        font=lambda: None,
        angular_backend=backend,
        preferences={},
    )
    studio_qt.owned.append(shell)
    assert_tabs_fit(shell)
    assert shell.tabs.count() == 5 and shell.about.text()
    if selection != "valid":
        panels = [view.__self__ for view in shell.shape_generators_tool.views]
        for task in panels:
            if isinstance(task, app.MedialPanel) and selection == "stale":
                continue
            error = (
                "Selected glyphs changed"
                if selection == "stale"
                else "Selection unavailable"
            )
            assert error in task.subtitle.text()
            assert not task.grid.rows
        monkeypatch.setattr(app.Tool, "selected_names", lambda self: ["A"])
        for task in panels:
            task.reselect()
            assert task.names == ["A"] and task.key is not None
        return
    angular = next(
        child for child in shell.children if isinstance(child, app.AngularPanel)
    )
    assert angular.grid.rows[0].glyph_name == "A"
    assert not angular.ready()
    for index in range(shell.tabs.count()):
        shell.tabs.setCurrentIndex(index)
        assert missing_help(shell.widget) == []
        if index < 5:
            assert shell.apply_button.statusTip().startswith(
                f"**{shell.apply_button.text()}**"
            )

    shell.tabs.setCurrentIndex(4)
    assert "Each new glyph" in shell.apply_button.statusTip()
    medial = next(
        view.__self__
        for view in shell.shape_generators_tool.views
        if isinstance(view.__self__, app.MedialPanel)
    )
    # Planned while the window was built, shown when the tab is opened.
    assert medial.status.text() and shell.status.text() == medial.status.text()
    shell.tabs.setCurrentIndex(0)
    assert "first-master" in shell.apply_button.statusTip()
    assert "exactly one selected occurrence" in shell.apply_button.statusTip()
    assert "exactly one selected occurrence" in angular.restore.statusTip()

    fixture.selection.clear()
    empty = app.show(
        package=lambda: fixture.pkg,
        font=lambda: None,
        angular_backend=OwnedBackend(()),
        preferences={},
    )
    studio_qt.owned.append(empty)
    from PySide6.QtWidgets import QLabel

    assert "Select glyph layers" in empty.tabs.widget(0).findChild(QLabel).text()
    assert not empty.apply_button.isEnabled()
    comb = empty.tabs.widget(1).findChildren(QLabel)
    assert any("Select glyphs" in one.text() for one in comb)


def test_generators_when_shown_then_fly_areas_bar_and_status(
    opened, monkeypatch, studio_qt
):
    from test_angularizzle_session import OwnedBackend
    from fontlabapp.studios.shape_generators import app, panel, myanmar

    fixture = opened(selection=("A",))
    monkeypatch.setattr(panel, "snapshot", lambda layer: layer.advanceWidth)
    source = NS(planner=lambda state: state)
    monkeypatch.setattr(
        panel,
        "import_module",
        lambda name: NS(ToolPanel=source, panel_type=lambda: source),
    )
    monkeypatch.setattr(
        panel.services.writer,
        "collect",
        lambda *a, **k: NS(rows=[], edits=2, problems=[], work=[]),
    )
    monkeypatch.setattr(myanmar, "panel_type", lambda: NS(survey=lambda *a: []))
    shell = app.show(
        package=lambda: fixture.pkg,
        font=lambda: None,
        angular_backend=OwnedBackend(()),
        preferences={},
    )
    studio_qt.owned.append(shell)
    shell.tabs.setCurrentIndex(1)
    comb = next(
        view.__self__
        for view in shell.shape_generators_tool.views
        if getattr(view.__self__, "mode", "") == "comb"
    )
    assert comb.names_list.item(0).text() == "A"
    assert comb.master_input.every() and len(comb.master_input.names()) == 2
    assert not comb.discard_button.isHidden()
    assert shell.status.text() == "2 changes for 1 selected glyph"
    comb.master_input.all_box.setChecked(False)
    assert comb.master_input.names() == [comb.master_input.current()]
    assert not comb.ready()
