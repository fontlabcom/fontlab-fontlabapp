# this_file: tests/test_fontui_node_editor.py
"""Shared-shell Node Editor controls, accepted actions and retryable teardown."""

import importlib
import sys
from types import SimpleNamespace as NS

import pytest
from _studio_qt import assert_tabs_fit, studio_qt  # noqa: F401


@pytest.fixture
def ui(studio_qt, monkeypatch):  # noqa: F811
    monkeypatch.delitem(sys.modules, "fontlabapp.fontui.node_editor.ui", raising=False)
    module = importlib.import_module("fontlabapp.fontui.node_editor.ui")
    gui = module.QtGui
    package = NS(id=7, master="Regular", masters=["Regular"])
    monkeypatch.setattr(module.scripting, "current_package", lambda *a: package)
    monkeypatch.setattr(module.fontui, "current_font", lambda: "font")
    views = []

    class View(module.Owned):
        def __init__(self, *a, **k):
            super().__init__(k["parent"])
            self.widget.setMinimumSize(220, 200)  # embedded TGlyph canvas
            self.calls, self.options = [], k
            self.model = NS(
                data="data", font=NS(invalidate=lambda: self.calls.append(("reread",)))
            )
            views.append(self)

        def load(self, *a):
            self.calls.append(("load", a))

        def refresh(self):
            self.calls.append(("refresh",))

        def set_overlay(self, value):
            self.calls.append(("overlay", value))

    monkeypatch.setattr(module.fontui, "glyph_view", View)
    monkeypatch.setattr(module.overlays, "literal", lambda *a: "overlay")
    monkeypatch.setattr(module.overlays, "per_glyph", lambda *a: "overlay")

    class Panel(gui.QDialog):
        COPY_HELP = "Copy coordinates to the clipboard."

        def __init__(self, parent):
            super().__init__(parent)
            self.package, self._bound_id = package, package.id
            self._snapshot_valid, self._connections = True, []
            self.close_button = gui.QPushButton("Close", self)
            self.apply_button = gui.QPushButton("Apply", self)
            self.reload_button = gui.QPushButton("Reload", self)
            self.timer = module.QtCore.QTimer(self)
            self.timer.start(10000)
            self.calls = []
            self.scope = gui.QComboBox(self)
            self.editor_layers = gui.QCheckBox("Layers", self)
            self.add_handles = gui.QCheckBox("Handles", self)
            self.compatible = gui.QCheckBox("Compatible", self)
            self.bases = gui.QCheckBox("Bases", self)
            self.table = gui.QTableWidget(self)
            self.nodes, self.pairs = gui.QTableWidget(self), gui.QTableWidget(self)
            self.status, self.subtitle = gui.QLabel(self), gui.QLabel(self)
            self.glyphs, self.current_master = [], "Regular"

        def intro(self):
            return "No glyphs."

        def refresh(self):
            self.calls.append("refresh")

        def tick(self):
            self.calls.append("tick")

        def apply(self):
            self.calls.append("copy")

        def reload(self):
            self.calls.append("reload")

        def summary(self, plan):
            return "1 contour · Skipped: " + ", ".join(plan.refused + plan.skipped)

    for name, cls in (("duplicate", "DuplicatePanel"), ("coordinates", "NodePanel")):
        monkeypatch.setitem(
            sys.modules, f"fontlabapp.fontui.node_editor.{name}", NS(**{cls: Panel})
        )
    made = NS(module=module, package=package, views=views, Panel=Panel)
    yield made
    for shell in tuple(module.OPEN_WINDOWS):
        shell.close()
    sys.modules.pop("fontlabapp.fontui.node_editor.ui", None)


def test_shell_has_four_embedded_tasks_read_only_preview_and_owned_close(ui):
    module = ui.module
    shell = module.show()
    assert [shell.tabs.tabText(i) for i in range(shell.tabs.count())] == [
        "Per glyph",
        "Duplicate nodes",
        "Two handles",
        "Coordinates",
    ]
    assert shell.about.text()
    assert ui.views[0].options["read_only"] and not ui.views[0].options["controls"]
    panels = [p for p in shell.children if isinstance(p, module.PanelOwner)]
    assert len(panels) == 2
    assert all(not p.panel.isWindow() for p in panels)
    assert all(p.panel.apply_button.isHidden() for p in panels)
    shell.tabs.setCurrentIndex(3)
    shell._run_action("refresh")
    shell._run_action("apply")
    assert panels[1].panel.calls == ["tick", "copy"]
    shell.close()
    assert shell._close_complete and shell not in module.OPEN_WINDOWS
    assert all(not p.panel.timer.isActive() and p.panel.package is None for p in panels)


def test_write_actions_accept_preview_discard_and_refuse_refresh(ui, monkeypatch):
    shell = ui.module.show()
    tab = next(p for p in shell.children if isinstance(p, ui.module.WriteTab))
    before = NS(
        bound={
            1: (NS(name="a"), NS(name="Regular", id=1)),
            2: (NS(name="b"), NS(name="Bold", id=2)),
        },
        skipped_layers=("b/Bold",),
    )

    def accepted():
        tab.session.accepted = before
        return NS(inserted=1, skipped=(), operations=(NS(layer=1),))

    monkeypatch.setattr(tab.session, "preview", accepted)
    monkeypatch.setattr(tab.session, "apply", lambda: {"inserted": 1})
    shell.tabs.setCurrentWidget(tab.widget)  # each tab keeps its own status
    tab.preview()
    assert "1 node to insert" in tab.details.text()
    assert "b/Bold" in shell.status.text() and "Bold" not in tab.details.text()
    with pytest.raises(ValueError, match="Discard"):
        tab.refresh()
    # Fontport keeps loaded glyphs: each drawing must first drop them.
    calls = [call[0] for call in ui.views[0].calls]
    assert calls[calls.index("load") - 1] == "reread"
    tab.apply()
    assert [call[0] for call in ui.views[0].calls][-2:] == ["reread", "refresh"]
    assert shell.status.text() == "Inserted 1 node."
    tab.discard_button.click()
    assert not tab.session.dirty
    tab.refresh()
    assert ui.views[0].calls[-1] == ("refresh",)


@pytest.mark.parametrize("index", [1, 2])
def test_empty_preview_clears_previous_plan_and_disables_apply(ui, monkeypatch, index):
    from fontlabapp.contours.nodes.duplicator.model import Layer, Source
    from fontlabapp.fontui.node_editor.session import native

    shell = ui.module.show()
    shell.tabs.setCurrentIndex(index)
    tab = next(t for t in shell.children if t.widget is shell.tabs.currentWidget())
    before = NS(
        context=(7, "Regular"),
        source=Source((Layer(1, 2, ()),), (1,), (), False),
        bound={1: (NS(name="a"), NS(name="Regular", id=1))},
        skipped_layers=(),
    )
    monkeypatch.setattr(native, "capture", lambda *a: before)
    tab.session.accepted = before
    shell.set_status("Preview ready.")
    assert shell.apply_button.isEnabled()
    shell.preview_button.click()
    assert not shell.apply_button.isEnabled()
    assert not tab.session.dirty
    assert shell.status.text() == "Nothing to change. Select on-curve nodes first."
    assert ui.views[0].calls[-1] == ("overlay", None)
    with pytest.raises(ValueError, match="Preview"):
        tab.session.apply()


@pytest.mark.parametrize(
    "result, message",
    [
        (
            {"profile": "current", "inserted": 0},
            "Nothing to insert. Select nodes first.",
        ),
        (
            {"inserted": 2, "skipped_layers": ("a/Bold",)},
            "Inserted 2 nodes. Skipped a/Bold.",
        ),
        (
            {"layers": 1, "skipped": 2, "skipped_layers": ("b", "a/Bold")},
            "Duplicated nodes on 1 layer. Skipped b, a/Bold.",
        ),
        (
            {"inserted": 3, "skipped": ((1, 2, 3, 4),), "pending_note": "Queued."},
            "Inserted 3 nodes. Skipped 1. Queued.",
        ),
        ({"inserted": 1, "undo_note": "Undo note."}, "Inserted 1 node. Undo note."),
        (
            {"layers": 1, "skipped": 2, "linked": {"a": ("=b",)}},
            "Duplicated nodes on 1 layer. Skipped 2.\na keeps its linked sidebearings (=b).",
        ),
    ],
)
def test_apply_reports_plain_counts_and_disclosures(ui, monkeypatch, result, message):
    shell = ui.module.show()
    cls = ui.module.DuplicateTab if "layers" in result else ui.module.WriteTab
    tab = next(t for t in shell.children if isinstance(t, cls))
    monkeypatch.setattr(tab.session, "apply", lambda: result)
    shell.tabs.setCurrentWidget(tab.widget)
    tab.apply()
    assert shell.status.text() == message


def test_per_glyph_controls_preview_refresh_apply(ui, monkeypatch):
    shell = ui.module.show()
    tab = next(p for p in shell.children if isinstance(p, ui.module.DuplicateTab))
    tab.panel.read_font()
    assert tab.panel.current_master == "Regular"
    tab.refresh()
    assert "reload" in tab.panel.calls
    tab.session.accepted = "accepted"
    with pytest.raises(ValueError, match="Discard"):
        tab.refresh()
    monkeypatch.setattr(
        tab.session,
        "preview",
        lambda: NS(
            work=[(NS(name="a"), NS(name="Regular"), [])],
            refused=["b"],
            skipped=["a/Bold"],
        ),
    )
    tab.preview()
    assert shell.status.text() == "1 contour · Skipped: b, a/Bold. Preview ready."
    monkeypatch.setattr(ui.module.scripting, "current_package", lambda *a: None)
    with pytest.raises(ValueError, match="captured font"):
        tab.panel.read_font()


def test_close_retries_failed_disconnect_and_keeps_owner(ui):
    shell = ui.module.show()
    tab = next(p for p in shell.children if isinstance(p, ui.module.CoordinatesTab))
    state = [False]
    signal = NS(disconnect=lambda slot: state[0])
    tab.panel._connections.append((signal, "slot"))
    with pytest.raises(RuntimeError, match="disconnect"):
        shell.close()
    assert shell in ui.module.OPEN_WINDOWS and tab in shell.children
    state[0] = True
    shell.close()
    assert shell._close_complete and not tab.panel._connections


def test_no_font_and_failed_build_leave_no_successful_shell(ui, monkeypatch):
    monkeypatch.setattr(ui.module.scripting, "current_package", lambda *a: None)
    empty = ui.module.show()
    assert "Open a font" in empty.status.text()
    empty.close()
    monkeypatch.setattr(ui.module.scripting, "current_package", lambda *a: ui.package)
    monkeypatch.setattr(
        ui.module.fontui,
        "glyph_view",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("preview fault")),
    )
    with pytest.raises(RuntimeError, match="preview fault"):
        ui.module.show()
    assert not ui.module.OPEN_WINDOWS


def test_preview_render_failure_discards_acceptance_and_empty_source_refuses(
    ui, monkeypatch
):
    shell = ui.module.show()
    for tab in [
        p
        for p in shell.children
        if isinstance(p, (ui.module.WriteTab, ui.module.DuplicateTab))
    ]:

        def accept(tab=tab):
            if isinstance(tab, ui.module.WriteTab):
                tab.session.accepted = NS(
                    bound={1: (NS(name="a"), NS(name="Regular", id=1))}
                )
                return NS(inserted=1, skipped=(), operations=(NS(layer=1),))
            tab.session.accepted = "stamp"
            return NS(work=[(NS(name="a"), NS(name="Regular"), [])])

        monkeypatch.setattr(tab.session, "preview", accept)
        monkeypatch.setattr(
            tab.preview_view,
            "load",
            lambda *a: (_ for _ in ()).throw(RuntimeError("draw fault")),
        )
        with pytest.raises(RuntimeError, match="draw fault"):
            tab.preview()
        assert not tab.session.dirty
    tab = next(p for p in shell.children if isinstance(p, ui.module.WriteTab))

    def empty():
        tab.session.accepted = NS(bound={})
        return NS(inserted=0)

    monkeypatch.setattr(tab.session, "preview", empty)
    with pytest.raises(ValueError, match="Select a glyph"):
        tab.preview()


@pytest.mark.parametrize("as_property", [False, True])
def test_coordinates_follow_only_active_tab_and_contain_errors(
    ui, monkeypatch, as_property
):
    shell = ui.module.show()
    tab = next(p for p in shell.children if isinstance(p, ui.module.CoordinatesTab))
    tab.panel.signature = ("a", "Regular", ())
    tab.follow()
    assert not ui.views[0].calls
    shell.tabs.setCurrentIndex(3)
    if as_property:
        monkeypatch.setattr(shell, "tabs", NS(currentWidget=tab.widget))
    tab.follow()
    assert ui.views[0].calls[-1] == ("load", ("a", "Regular"))
    tab.panel._snapshot_valid = False
    tab.follow()
    tab.panel._snapshot_valid = True
    errors = []
    tab.panel.show_error = errors.append
    monkeypatch.setattr(
        tab.preview_view,
        "load",
        lambda *a: (_ for _ in ()).throw(RuntimeError("draw fault")),
    )
    tab.follow()
    assert len(errors) == 1 and "draw fault" in shell.status.text()


def test_public_lazy_factories_open_same_window(ui, monkeypatch):
    from fontlabapp.fontui import node_editor as editor
    from fontlabapp.studios import node_editor

    expected = object()
    monkeypatch.setattr(ui.module, "show", lambda parent=None: expected)
    assert editor.show() is expected
    assert node_editor.show() is expected
    # The Scriptmix launcher that calls this factory is covered in Scriptmix.


def test_coordinate_timer_stop_failure_retains_owner_for_retry(ui):
    shell = ui.module.show()
    tab = next(p for p in shell.children if isinstance(p, ui.module.CoordinatesTab))
    tab.panel.timer.stop()
    active = [True]
    tab.panel.timer = NS(stop=lambda: None, isActive=lambda: active[0])
    with pytest.raises(RuntimeError, match="timer did not stop"):
        shell.close()
    assert shell in ui.module.OPEN_WINDOWS
    active[0] = False
    shell.close()
    assert shell._close_complete


def test_write_failure_retains_owned_recovery_exception(ui, monkeypatch):
    shell = ui.module.show()
    tab = next(p for p in shell.children if isinstance(p, ui.module.WriteTab))
    error = RuntimeError("partial history")
    error.pending_nodes = (object(),)

    def fail():
        raise error

    monkeypatch.setattr(tab.session, "apply", fail)
    with pytest.raises(RuntimeError, match="partial history"):
        tab.apply()
    assert tab.last_error is error and tab.last_error.pending_nodes


def test_layers_change_discards_preview_and_keeps_handles_separate(ui):
    shell = ui.module.show()
    duplicate, handles = [
        t for t in shell.children if isinstance(t, ui.module.WriteTab)
    ]
    shell.tabs.setCurrentWidget(duplicate.widget)
    assert duplicate.session.mode == "current"
    assert duplicate.layers.y() < 40
    assert duplicate.layers.currentText() == "Current layer"
    duplicate.session.accepted = object()
    shell.set_status("Preview ready.")
    assert shell.apply_button.isEnabled()
    shell.refresh_button.click()
    assert "Discard" in shell.status.text() and duplicate.session.dirty
    duplicate.layers.setCurrentIndex(1)
    assert duplicate.layers.currentText() == "All foreground layers"
    assert duplicate.session.mode == "all" and not duplicate.session.dirty
    assert not shell.apply_button.isEnabled()
    assert ui.views[0].calls[-1] == ("overlay", None)
    duplicate.layers.setCurrentIndex(0)
    assert duplicate.session.mode == "current"
    assert handles.session.mode == "handles"


def test_real_node_controls_have_help_on_every_tab(ui, monkeypatch):
    from fontlabapp.qt.help import missing_help

    gui = ui.module.QtGui
    screen = ui.module.QtCore.QRect(0, 0, 1024, 768)
    monkeypatch.setattr(
        sys.modules["fontlabapp.fontui.appshell"],
        "available_geometry",
        lambda _: screen,
    )

    class Dialog(gui.QDialog):
        palette = property(gui.QDialog.palette)

    monkeypatch.setattr(gui, "QDialog", Dialog)
    monkeypatch.setattr(ui.module.scripting, "names_selected_names", lambda: [])
    monkeypatch.setitem(sys.modules, "fontlab", NS(CurrentGlyph=lambda: None))
    modules = (
        "fontlabapp.contours.panel.ui",
        "fontlabapp.glyphs.names.ui",
        "fontlabapp.fontui.node_editor.duplicate",
        "fontlabapp.fontui.node_editor.coordinates",
    )
    for name in modules:
        monkeypatch.delitem(sys.modules, name, raising=False)
    try:
        shell = ui.module.show()
        assert_tabs_fit(shell)
        assert shell.preview_box.width() >= 220
        for index in range(shell.tabs.count()):
            shell.tabs.setCurrentIndex(index)
            assert missing_help(shell.widget) == [], shell.tabs.tabText(index)
            if shell.tabs.tabText(index) == "Coordinates":
                assert "tab-separated" in shell.apply_button.statusTip()
    finally:
        for name in modules:
            sys.modules.pop(name, None)


@pytest.mark.parametrize("index", [1, 2])
def test_node_preview_refuses_embedded_background_before_loading_foreground(
    ui, monkeypatch, index
):
    shell = ui.module.show()
    shell.tabs.setCurrentIndex(index)
    tab = next(t for t in shell.children if t.widget == shell.tabs.currentWidget())
    layer = NS(name="Regular", id=1, isGeometryView=True)

    def accepted():
        tab.session.accepted = NS(bound={1: (NS(name="A"), layer)}, skipped_layers=())
        return NS(inserted=1, skipped=(), operations=(NS(layer=1),))

    monkeypatch.setattr(tab.session, "preview", accepted)
    shell.preview_button.click()
    assert not tab.session.dirty and "foreground" in shell.status.text()
    assert all(call[0] != "load" for call in ui.views[0].calls)


def test_tabs_when_shown_then_areas_and_no_buttons_in_pages(ui):
    shell = ui.module.show()
    pages = {p.widget: p for p in shell.children if hasattr(p, "areas")}
    expected = [
        ["inputs", "process"],
        ["inputs", "process"],
        ["process"],
        ["inputs", "process"],
    ]
    for index, areas in enumerate(expected):
        shell.tabs.setCurrentIndex(index)
        page = pages[shell.tabs.currentWidget()]
        assert sorted(page.areas) == areas, shell.tabs.tabText(index)
        buttons = [
            b
            for area in page.areas.values()
            for b in area.findChildren(ui.module.QtGui.QPushButton)
        ]
        assert buttons == [], shell.tabs.tabText(index)
