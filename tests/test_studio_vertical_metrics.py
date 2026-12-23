# this_file: tests/test_studio_vertical_metrics.py
"""Vertical Metrics & Zones (A12): parity with the 8 Scriptmix scripts, dry runs and one labelled Undo step.

The app writes master and font-info values, not glyph layers, so each Apply
goes through the original's route-A writer with the app label; the tests
record that one writer call (label, masters, fields) and check that
``AppShell.history`` is never called. Read-only parts (Diagram, Nodes Near
Zones, Reporter) are checked to call no writer and set no font attribute.
Ported functions are compared with the Scriptmix originals by AST.
"""

from _demo_support import stub_natives

import ast
import importlib
import inspect
import sys
from types import SimpleNamespace as NS

import pytest
from _studio_pages import check_pages
from _studio_qt import studio_qt  # noqa: F401 - fixture
from _vertical_metrics_originals import ORIGINALS

PKG = "fontlabapp.studios.vertical_metrics"
FIELDS8 = [
    "openTypeOS2TypoAscender",
    "openTypeOS2TypoDescender",
    "openTypeOS2TypoLineGap",
    "openTypeHheaAscender",
    "openTypeHheaDescender",
    "openTypeHheaLineGap",
    "openTypeOS2WinAscent",
    "openTypeOS2WinDescent",
]


def _forget_studio_children():
    import fontlabapp.studios as studios

    for name in [n for n in sys.modules if n.startswith("fontlabapp.studios.")]:
        sys.modules.pop(name)
        studios.__dict__.pop(name.split(".")[2], None)


@pytest.fixture(autouse=True)
def fresh_studios():
    _forget_studio_children()
    yield
    _forget_studio_children()


# Fakes ---------------------------------------------------------------------------
class Box:
    def __init__(self, low, high):
        self.low, self.high = low, high

    def y(self):
        return self.low

    def height(self):
        return self.high - self.low

    def width(self):
        return 0 if self.high == self.low else 500


class Node:
    def __init__(self, x, y):
        self.x, self.y = x, y

    def isOn(self):  # noqa: N802 - FontLab name
        return True


class Contour:
    def __init__(self, points):
        self.points = points

    def nodes(self):
        return [Node(x, y) for x, y in self.points]

    def path(self):
        from PySide6.QtGui import QPainterPath

        path = QPainterPath()
        path.moveTo(*self.points[0])
        for point in self.points[1:]:
            path.lineTo(*point)
        path.closeSubpath()
        return path


class Shape:
    def __init__(self, points, component=None):
        from PySide6.QtGui import QTransform

        self.contour = Contour(points)
        self.transform = QTransform()
        self.shapeData = NS(componentGlyph=component) if component else None

    def getContours(self):  # noqa: N802 - FontLab name
        return [self.contour]


class Layer:
    def __init__(self, low, high, *, points=None, null=False):
        self.boundingBox = Box(low, high)
        self.span = (low, high) if high != low else None
        self.isNull = null
        self.advanceWidth = 500
        pts = (
            points
            if points is not None
            else [(0, low), (400, low), (400, high), (0, high)]
        )
        self.shapes = [Shape(pts)] if high != low else []


class Glyph:
    def __init__(self, name, layers):
        self.name, self.layers, self.isNull = name, layers, False

    def findLayer(self, master):  # noqa: N802 - FontLab name
        return self.layers.get(master)


def glyph_set():
    """H, O, x, o, b and p in two masters; O/o overshoot by 12/10, Bold H has a node 3 units above 700."""

    def two(low, high, **kw):
        return {"Regular": Layer(low, high, **kw), "Bold": Layer(low, high, **kw)}

    glyphs = {
        "H": two(0, 700),
        "O": two(-12, 712),
        "x": two(0, 500),
        "o": two(-10, 510),
        "b": two(0, 760),
        "p": two(-240, 500),
        "space": two(0, 0),
    }
    glyphs["H"]["Bold"] = Layer(0, 703, points=[(0, 0), (400, 0), (400, 703), (0, 700)])
    return {name: Glyph(name, layers) for name, layers in glyphs.items()}


class Package:
    """Two masters; per-master metric values and font info; every font attribute write is logged."""

    axes = []

    def location(self, master):
        return {}

    @property
    def italicAngle_value(self):
        return self.angles[self.master]

    def __init__(self, log):
        d = object.__setattr__
        d(self, "log", log)
        d(self, "id", 7)
        d(self, "masters", ["Regular", "Bold"])
        d(self, "master", "Regular")
        d(self, "values", {
            "Regular": {"ascender_value": 750.0, "descender_value": -250.0, "xHeight_value": 500.0,
                        "capsHeight_value": 700.0, "lineGap_value": 0.0},
            "Bold": {"ascender_value": 760.0, "descender_value": -240.0, "xHeight_value": 510.0,
                     "capsHeight_value": 710.0, "lineGap_value": 0.0},
        })  # fmt: skip
        d(
            self,
            "font_info",
            {m: dict.fromkeys(FIELDS8, 0) for m in ("Regular", "Bold")},
        )
        d(self, "glyphs", glyph_set())
        d(self, "zones", {})
        d(self, "angles", {"Regular": 0.0, "Bold": -12.0})

    def __getattr__(self, name):
        if name.endswith("_value"):
            return self.values[self.master][name]
        raise AttributeError(name)

    def __setattr__(self, name, value):
        self.log.append(("set", name, value))
        object.__setattr__(self, name, value)

    def setMaster(self, master, notify=True):  # noqa: N802 - FontLab name
        object.__setattr__(self, "master", master)

    @property
    def info(self):
        return NS(**self.font_info[self.master])

    def findName(self, name):  # noqa: N802 - FontLab name
        return self.glyphs.get(name)


def zone_data():
    from fontlabapp.metrics.zones import data

    return data


def initial_zones(pkg):
    d = zone_data()
    origin = d.Origin("x-height", b"tags-and-lock")
    for master in pkg.masters:
        pkg.zones[master] = d.Zones(top=(d.Zone(500.0, 8.0, "x-height", origin),),
                                    bottom=(d.Zone(0.0, 12.0, "baseline"),))  # fmt: skip


class ZoneNative:
    """``metrics.zones.native`` as the Zones tab calls it; ``apply`` writes the fake package."""

    class RowRefusal(ValueError):
        pass

    def __init__(self, pkg, writes):
        self.pkg, self.writes, self.fail = pkg, writes, None

    def capture(self, package_id):
        d = zone_data()
        assert package_id == self.pkg.id
        return d.Snapshot(self.pkg.id, "Regular", tuple(
            d.Master(m, self.pkg.values[m]["xHeight_value"], self.pkg.values[m]["capsHeight_value"], self.pkg.zones[m])
            for m in self.pkg.masters))  # fmt: skip

    def bounds(self, snapshot, master):
        return (-10.0, 520.0), (-12.0, 724.0)

    def backend(self, package_id, *, title):
        return NS(apply=lambda before, changes: self.apply(before, changes, title))

    def apply(self, before, changes, title):
        if self.fail is not None:
            raise self.fail
        self.writes.append(
            ("zones", title, [c.master for c in changes], [c.after for c in changes])
        )
        for change in changes:
            self.pkg.zones[change.master] = change.after
        return self.capture(self.pkg.id)


class Angles:
    MIN_ANGLE, MAX_ANGLE = -45.0, 45.0

    def __init__(self, pkg, writes):
        self.pkg, self.writes = pkg, writes

    def capture(self, package):
        return NS(
            package_id=package.id,
            current_master=package.master,
            angles=tuple(self.pkg.angles.items()),
        )

    def apply(self, snapshot, proposed, *, undo_name):
        if snapshot != self.capture(self.pkg):
            raise ValueError("Source angles or masters changed; refresh this tool.")
        changed = [m for m, old in snapshot.angles if proposed[m] != old]
        self.writes.append(("angles", undo_name, {m: proposed[m] for m in changed}))
        self.pkg.angles.update({m: proposed[m] for m in changed})
        return changed


def fake_backends(pkg, writes):
    from fontlabapp.core.history import masters as font_history
    from fontlabapp.metrics import master_writer
    from fontlabapp.metrics.zones import editor, model, rows

    def write_master_metrics(package, request, title):
        writes.append(("master metrics", title, request))
        for master, fields in request.items():
            for field, value in fields.items():
                pkg.values[master][
                    master_writer.FIELDS[master_writer.ALIASES.get(field, field)]
                ] = value
        return NS(pending_updates=0, pending_note="")

    history = NS(require_font_window=lambda package: writes.append(("font window", package.id)) and None,
                 RolledBackError=font_history.RolledBackError, THREAD_TEXT=font_history.THREAD_TEXT,
                 WINDOW_TEXT=font_history.WINDOW_TEXT)  # fmt: skip
    reports = NS(fonts=2, rows=[("A", "Regular"), ("B", "Regular"), ("B", "Bold")])
    return NS(
        master_metrics=NS(FIELDS=master_writer.FIELDS, ALIASES=master_writer.ALIASES,
                          write_master_metrics=write_master_metrics),
        font_history=history,
        zones=model, zone_rows=rows, zone_data=zone_data(), zone_editor=editor,
        zone_native=ZoneNative(pkg, writes),
        extent=NS(vertical_extent=lambda layer: layer.span),
        angles=Angles(pkg, writes),
        reporter=NS(native=NS(capture=lambda: reports), model=NS(render=lambda report: "typoAscender 750 …")),
        panel=NS(muted=lambda widget: "#888888"),
    )  # fmt: skip


class Recorder:
    """Stands in for ``AppShell.history``: this app must never call it."""

    def __init__(self):
        self.calls = []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))


@pytest.fixture
def opened(studio_qt, monkeypatch):  # noqa: F811
    from PySide6.QtWidgets import QWidget

    class QtPreview(QWidget):
        def __init__(self):
            super().__init__()
            self.calls = []

        def __getattr__(self, name):
            if name.startswith("_"):
                raise AttributeError(name)
            return lambda *args: self.calls.append((name, *args))

    class Gauge(QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.angles, self.masters = None, []

        def set_angles(self, angles):
            self.angles = list(angles)

    def open_app(selection=("H", "O"), zones=True, entry="show"):
        log, writes = [], []
        pkg = Package(log)
        if zones:
            initial_zones(pkg)
        found = fake_backends(pkg, writes)
        legacy = [NS(name=n) for n in pkg.glyphs]
        selected = {i for i, g in enumerate(legacy) if g.name in selection}
        fontlab = NS(FontMetrics=lambda package, master: NS(**{k[:-6]: v for k, v in pkg.values[master].items()}),
                     CurrentFont=lambda: NS(glyphs=legacy))  # fmt: skip
        monkeypatch.setitem(sys.modules, "fontlab", fontlab)
        monkeypatch.setitem(
            sys.modules, "FL", NS(fl=NS(font=legacy, Selected=lambda i: i in selected))
        )
        shared = importlib.import_module(f"{PKG}._shared")
        monkeypatch.setattr(shared, "backends", lambda: found)
        calculate = importlib.import_module(f"{PKG}.calculate")
        monkeypatch.setattr(calculate, "current_package", lambda expected=None: pkg)
        info = []

        def write_font_info(package, changes, *, undo_name):
            info.append((undo_name, list(changes)))
            writes.append(
                ("font info", undo_name, [(m, k, v) for m, k, _old, v in changes])
            )
            for master, key, _old, value in changes:
                pkg.font_info[master][key] = value
            return {"changed": sum(1 for c in changes if c[2] != c[3])}

        monkeypatch.setattr(calculate, "write_font_info", write_font_info)
        diagram = importlib.import_module(f"{PKG}.diagram")
        chosen = []
        monkeypatch.setattr(diagram, "current_package", lambda expected=None: pkg)
        monkeypatch.setattr(
            diagram,
            "select_glyphs",
            lambda names, package_id: chosen.append((names, package_id)) or names,
        )
        angle = importlib.import_module(f"{PKG}.angle")
        monkeypatch.setattr(angle, "vertical_metrics_views", lambda: NS(Gauge=Gauge))
        _kerning = importlib.import_module("fontlabapp.studios._kerning")
        monkeypatch.setattr(_kerning, "names_selected_names", lambda: list(selection))
        studio = importlib.import_module(PKG)
        # Patch the Tool class the shell really builds (another test may have loaded a second _kerning copy).
        tool_type = importlib.import_module("fontlabapp.studios._kerning_app").Tool
        monkeypatch.setattr(
            sys.modules[tool_type.__module__],
            "names_selected_names",
            lambda: list(selection),
        )
        preview = QtPreview()
        launch = (
            studio.show
            if entry == "show"
            else getattr(importlib.import_module(f"{PKG}.app"), entry)
        )
        shell = launch(
            package=lambda: pkg,
            font=lambda: "font",
            preview=lambda shell, tool: preview,
        )
        studio_qt.owned.append(shell)
        recorder = Recorder()
        shell.history = recorder
        tool = shell.kerning_tool
        panels = {
            title: view.__self__
            for title, view in zip(
                studio.TAB_TITLES[:2]
                if entry == "show_font_metrics"
                else studio.TAB_TITLES,
                tool.views,
                strict=True,
            )
        }
        return NS(shell=shell, tool=tool, pkg=pkg, preview=preview, panels=panels, studio=studio, log=log,
                  writes=writes, history=recorder, found=found, selected=chosen, info=info)  # fmt: skip

    return open_app


def tab_buttons(panel, kind):
    """The buttons of a tab: in its areas and in the action bar."""
    return [*panel.widget.findChildren(kind), *getattr(panel, "tab_buttons", ())]


def apply_button(panel):
    """Use the same Apply button as the designer, on the panel's own tab."""
    shell = panel.tool.shell
    shell.tabs.setCurrentWidget(panel.widget)
    return shell.apply_button


def table_rows(table):
    return [
        tuple(table.cell(r, c) for c in range(table.view.columnCount()))
        for r in range(table.count())
    ]


def font_writes(app):
    """Font attribute writes other than switching the master (reads restore it with setMaster)."""
    return [entry for entry in app.log if entry[1] != "master"]


# Shell, registry, lazy loading ---------------------------------------------------------
def test_show_when_opened_then_six_tabs_tmetrics_preview_and_masters(opened):
    app = opened()
    assert [app.shell.tabs.tabText(i) for i in range(app.shell.tabs.count())] == [
        "Metrics table", "Calculate", "Zones", "Italic angle", "Diagram", "Overview"]  # fmt: skip
    assert app.shell.about.text()
    assert (
        app.shell.preview is app.preview
        and ("set_layer", "Regular") in app.preview.calls
    )
    assert app.tool.app == "Vertical Metrics & Zones" and app.tool.masters == [
        "Regular",
        "Bold",
    ]
    assert app.writes == [] and font_writes(app) == [] and app.history.calls == []


@pytest.mark.parametrize("entry", ["show_vertical_metrics", "show_font_metrics"])
def test_menu_when_opened_then_selection_and_help_on_every_tab(opened, entry):
    from fontlabapp.qt.help import missing_help
    from PythonQt import QtGui

    app = opened(entry=entry)
    shell = app.shell
    assert ("set_text", "/H/O") in app.preview.calls
    for i in range(shell.tabs.count()):
        shell.tabs.setCurrentIndex(i)
        assert missing_help(shell.widget) == [], shell.tabs.tabText(i)
        for label in shell.tabs.currentWidget().findChildren(QtGui.QLabel):
            if label.buddy() is not None:
                assert label.statusTip() == label.buddy().statusTip()
        buttons = [
            b.text()
            for b in shell.widget.findChildren(QtGui.QPushButton)
            if b.isVisible()
        ]
        assert buttons.count("Close") == 1
        assert buttons.count("Refresh") == int(shell.tabs.tabText(i) != "About"), (
            shell.tabs.tabText(i)
        )
    assert app.writes == [] and font_writes(app) == []


def calculate_tab(app):
    panel = app.panels["Calculate"]
    app.shell.tabs.setCurrentWidget(panel.widget)
    return panel


def revert(panel):
    buttons = tab_buttons(panel, type(apply_button(panel)))
    next(button for button in buttons if button.text() == "Revert").click()


@pytest.mark.parametrize("title", ["Metrics table", "Zones", "Italic angle", "Calculate"])
def test_apply_when_other_tab_has_draft_then_refuse_before_write(opened, title):
    app = opened()
    metrics = app.panels["Metrics table"]
    zones = app.panels["Zones"]
    panel = app.panels[title]
    other = zones if panel is metrics else metrics
    if title in ("Metrics table", "Zones"):
        zones.grid.set_cell(0, 2, "14")
    if title == "Italic angle":
        panel.spins["Regular"].setValue(-8.5)
    if title == "Calculate":
        calculate_tab(app).padding.setValue(1)
    metrics.grid.set_cell(0, 1, "753")
    assert apply_button(panel).isEnabled()
    apply_button(panel).click()
    assert not app.writes and not font_writes(app)
    assert "revert" in app.shell.status.text().lower()
    assert metrics.grid.cell(0, 1) == "753"
    assert panel.dirty() and other.dirty()
    revert(other)
    apply_button(panel).click()
    assert len([w for w in app.writes if w[0] != "font window"]) == 1


def test_angle_when_display_rounds_then_only_edited_master_is_written(opened):
    app = opened()
    app.pkg.angles["Bold"] = -12.34
    app.tool.reload()
    panel = app.panels["Italic angle"]
    assert panel.spins["Bold"].value() == -12.3
    assert not apply_button(panel).isEnabled()
    panel.spins["Bold"].setValue(-13)
    panel.spins["Bold"].setValue(-12.3)
    assert not panel.dirty()
    panel.spins["Regular"].setValue(-8.5)
    assert panel.gauge.angles == [("Regular", -8.5), ("Bold", -12.34)]
    apply_button(panel).click()
    assert app.writes == [
        ("angles", "Vertical Metrics: set italic angle of Regular", {"Regular": -8.5})
    ]
    assert app.pkg.angles["Bold"] == -12.34


def test_calculate_when_opening_other_tabs_then_no_scan_until_first_visit(opened, monkeypatch):
    calculate = importlib.import_module(f"{PKG}.calculate")
    calls = []
    scan = calculate.scan_bounds

    def counted(package):
        calls.append(package.id)
        return scan(package)

    monkeypatch.setattr(calculate, "scan_bounds", counted)
    app = opened()
    app.shell.tabs.setCurrentWidget(app.panels["Zones"].widget)
    assert not calls
    panel = calculate_tab(app)
    assert calls == [app.pkg.id] and panel.plan
    app.shell.tabs.setCurrentWidget(app.panels["Zones"].widget)
    calculate_tab(app)
    assert calls == [app.pkg.id]


def test_calculate_when_gathering_records_then_deadline_already_applies(opened, monkeypatch):
    app = opened()
    calculate = importlib.import_module(f"{PKG}.calculate")
    clock = iter((0, 3))
    monkeypatch.setattr(calculate, "time", NS(monotonic=lambda: next(clock)))

    def unexpected_lookup(name):
        pytest.fail("Looked up a glyph after the scan deadline")

    monkeypatch.setattr(type(app.pkg), "findName", lambda self, name: unexpected_lookup(name))
    with pytest.raises(ValueError, match="too large"):
        calculate.scan_bounds(app.pkg)


def test_calculate_when_first_scan_fails_then_refresh_restores_subtitle(opened, monkeypatch):
    app = opened()
    calculate = importlib.import_module(f"{PKG}.calculate")

    def failed_scan(package):
        raise ValueError("Scan interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(calculate, "scan_bounds", failed_scan)
        panel = calculate_tab(app)
        assert "Scan interrupted" in panel.subtitle.text()
        assert not panel.plan and not app.shell.apply_button.isEnabled()
    app.shell.refresh_button.click()
    assert panel.plan and app.shell.apply_button.isEnabled()
    assert "Refresh after editing outlines" in panel.subtitle.text()


def test_calculate_when_preview_pending_then_refresh_requires_revert(opened):
    app = opened()
    panel = calculate_tab(app)
    panel.group_checks[0].setChecked(True)
    app.shell.preview_button.click()
    before = table_rows(panel.grid)
    app.pkg.glyphs["H"].layers["Regular"].boundingBox.high = 991
    app.shell.refresh_button.click()
    assert table_rows(panel.grid) == before and panel.bounds["Regular"][1] == 760
    assert "revert" in app.shell.status.text().lower()
    revert(panel)
    assert not panel.plan and not app.shell.apply_button.isEnabled()
    app.shell.refresh_button.click()
    assert panel.bounds["Regular"][1] == 991 and panel.plan[0][3] == 991
    assert not app.writes


def test_calculate_when_padding_overflows_then_clear_rows_and_disable_apply(opened):
    app = opened()
    app.pkg.glyphs["H"].layers["Regular"].boundingBox.high = 32700
    panel = calculate_tab(app)
    assert panel.grid.count() and app.shell.apply_button.isEnabled()
    panel.padding.setValue(100)
    assert "16-bit" in app.shell.status.text()
    assert not panel.plan and not panel.grid.count()
    assert not app.shell.apply_button.isEnabled()
    panel.padding.setValue(10)
    assert panel.plan[0][3] == 32710 and app.shell.apply_button.isEnabled()


def test_refresh_when_reporting_then_keeps_other_tabs_edits(opened):
    app = opened()
    metrics = app.panels["Metrics table"]
    metrics.grid.set_cell(0, 1, "753")
    for title in ("Diagram", "Calculate"):
        panel = app.panels[title]
        app.shell.tabs.setCurrentWidget(panel.widget)
        if title == "Calculate":
            revert(panel)
        panel.grid.set_rows([])
        app.shell.refresh_button.click()
        assert panel.grid.count() > 0
        assert metrics.grid.cell(0, 1) == "753"
    assert app.writes == [] and font_writes(app) == []


def test_preview_when_selection_read_fails_then_window_stays_usable(
    opened, monkeypatch
):
    def failed():
        raise ValueError("Selection changed.")

    app = opened()
    monkeypatch.setattr(app.tool, "selected_names", failed)
    importlib.import_module(f"{PKG}.app").configure(app.shell)
    assert "Selection changed." in app.shell.status.text()
    assert app.panels["Metrics table"].grid.count() == 2


def test_registry_when_imported_then_lazy_and_shared_tool():
    from fontlabapp import studios
    import fontlabapp.studios.vertical_metrics as vm

    assert vm.register_tabs() == vm.TAB_TITLES == vm.register_tabs()
    assert [s.title for s in studios.tabs(vm.APP)] == list(vm.TAB_TITLES)
    shell = NS()
    assert vm.tool_for(shell) is vm.tool_for(shell) and vm.tool_for(shell).app == vm.APP
    assert not any(
        n.endswith(("zones", "angle", "diagram"))
        for n in sys.modules
        if n.startswith("fontlabapp.studios.")
    )


def test_backends_when_loaded_then_reuse_the_route_a_writers():
    from fontlabapp.core import scripting

    found = scripting.vertical_metrics_backends()
    assert (
        found.master_metrics.write_master_metrics
        and found.font_history.require_font_window
    )
    assert (
        found.zone_native.backend and found.zone_native.capture and found.zones.Editor
    )
    assert (
        found.angles.apply
        and found.reporter.native.capture
        and found.reporter.model.render
    )
    assert found.extent.vertical_extent and found.panel.muted and found.zone_data.Zones


def test_views_helper_when_called_then_angle_gauge_module(studio_qt, monkeypatch):  # noqa: F811
    from fontlabapp.core import scripting

    monkeypatch.delitem(sys.modules, "fontlabapp.masters.angles.views", raising=False)
    assert scripting.vertical_metrics_views().Gauge
    sys.modules.pop("fontlabapp.masters.angles.views", None)


def test_label_when_built_then_app_prefix_and_unique_masters(studio_qt):  # noqa: F811
    from fontlabapp.studios.vertical_metrics import _shared

    assert (
        _shared.label("set zones", ["Bold", "Regular", "Bold"])
        == "Vertical Metrics: set zones of Bold, Regular"
    )
    assert (
        _shared.plural(1, "zone") == "1 zone" and _shared.plural(2, "zone") == "2 zones"
    )


def test_native_module_when_dunder_then_attribute_error(studio_qt):  # noqa: F811
    from fontlabapp.studios.vertical_metrics import _shared, zones

    with pytest.raises(AttributeError):
        _shared.fontlab.__wrapped__  # noqa: B018
    with pytest.raises(AttributeError):
        zones.outline_extent.__wrapped__  # noqa: B018


# Parity -------------------------------------------------------------------------------
def _definitions(source, names):
    tree = ast.parse(source)
    kinds = (ast.FunctionDef, ast.ClassDef)
    return [ast.dump(n) for n in tree.body if isinstance(n, kinds) and n.name in names]


PORTS = {
    "Calculate Vertical Metrics": "calculate",
    "Master Metrics Table": "table",
    "Suggest Zones From Overshoots": "zones",
    "Vertical Metrics Diagram": "diagram",
    "Nodes Near Zones": "diagram",
}


@pytest.mark.parametrize("title", sorted(PORTS))
def test_ported_code_when_compared_then_ast_equal_to_scriptmix(studio_qt, title):  # noqa: F811
    module = importlib.import_module(f"{PKG}.{PORTS[title]}")
    path, digest, names, source = ORIGINALS[title]
    assert len(digest) == 64 and path.startswith("Scripts/") and names
    if title == "Calculate Vertical Metrics":
        # The deadline now includes glyph collection, covered by the scan tests above.
        names = [name for name in names if name != "scan_bounds"]
    if title == "Vertical Metrics Diagram":
        # Painting now includes a scrollable ruler per master. Check its geometry below.
        names = [name for name in names if name != "Diagram"]
    ported = "\n\n".join(inspect.getsource(getattr(module, n)) for n in names)
    assert _definitions(ported, names) == _definitions(source, names), title


def test_originals_when_listed_then_all_eight_a12_scripts_are_pinned():
    assert sorted(ORIGINALS) == sorted(
        [*PORTS, "Italic Angle", "Alignment Zones", "Vertical Metrics Reporter"]
    )


def test_constants_when_compared_then_scriptmix_options_and_defaults(studio_qt):  # noqa: F811
    calculate = importlib.import_module(f"{PKG}.calculate")
    zones = importlib.import_module(f"{PKG}.zones")
    diagram = importlib.import_module(f"{PKG}.diagram")
    table = importlib.import_module(f"{PKG}.table")
    assert calculate.METRIC_FIELDS == FIELDS8 and [g[1] for g in calculate.GROUPS] == [
        FIELDS8[:3],
        FIELDS8[3:6],
        FIELDS8[6:],
    ]
    assert zones.GLYPHS == ("H", "O", "x", "o") and [r[0] for r in zones.RULES] == [
        "baseline",
        "x-height",
        "caps",
    ]
    assert diagram.TOLERANCE == (1, 30, 4) and diagram.SAMPLE == ("H", "x", "b", "p")
    assert table.MASTER_FIELDS == ["ascender", "descender", "xHeight", "capHeight"]


# Metrics table --------------------------------------------------------------------------
def test_metrics_table_when_edited_then_dry_run_and_one_labelled_write(opened):
    app = opened()
    panel = app.panels["Metrics table"]
    assert table_rows(panel.grid) == [
        ("Regular", "750", "-250", "500", "700"),
        ("Bold", "760", "-240", "510", "710"),
    ]
    assert not apply_button(panel).isEnabled()
    panel.grid.set_cell(1, 4, "720")
    assert table_rows(panel.dry) == [("Bold · Cap height", "710", "720")]
    assert panel.changes == [("Bold", "capHeight", 710.0, 720.0)]
    apply_button(panel).click()
    assert app.writes == [("font window", 7), ("master metrics", "Vertical Metrics: set metrics of Bold",
                                                 {"Bold": {"capHeight": 720.0}})]  # fmt: skip
    assert (
        app.pkg.values["Bold"]["capsHeight_value"] == 720.0 and app.history.calls == []
    )
    assert app.tool.status.startswith(
        "Changed 1 metric field"
    )
    assert table_rows(panel.dry) == []


def test_metrics_table_when_invalid_or_stale_then_refused_and_nothing_written(opened):
    app = opened()
    panel = app.panels["Metrics table"]
    panel.grid.set_cell(0, 3, "900")  # x-height above cap height
    assert (
        "Expected descender ≤ 0 ≤ x-height ≤ cap-height ≤ ascender." in app.tool.status
    )
    assert table_rows(panel.grid)[0][0] == "Regular" and panel.changes == []
    panel.grid.set_cell(0, 3, "abc")
    assert "Regular: enter numbers only." in app.tool.status
    panel.grid.set_cell(0, 3, "490")
    app.pkg.values["Regular"]["xHeight_value"] = 480.0  # changed under the tool
    apply_button(panel).click()
    assert "Regular xHeight changed since preview; refresh the tool." in app.tool.status
    assert [w for w in app.writes if w[0] == "master metrics"] == []


def test_metrics_table_when_row_selected_then_preview_shows_master(opened):
    app = opened()
    panel = app.panels["Metrics table"]
    panel.grid.select(1)
    assert app.preview.calls[-1] == ("set_layer", "Bold")


def test_metrics_table_when_nothing_to_change_or_no_font_then_refused(opened):
    app = opened()
    panel = app.panels["Metrics table"]
    panel.run(panel.apply)
    assert "Nothing to change." in app.tool.status
    table = importlib.import_module(f"{PKG}.table")
    assert table.write_changes(app.pkg, [("Bold", "ascender", 760.0, 760.0)], "t") == {
        "changed": 0
    }
    app.shell.package = lambda: None
    app.tool.reload()
    assert panel.grid.count() == 0 and panel.subtitle.text() == "Open a font first."
    panel.clear()
    assert panel.values == []


# Calculate and Reporter -----------------------------------------------------------------
def test_calculate_when_opened_then_typo_off_hhea_win_on_current_master(opened):
    app = opened()
    panel = calculate_tab(app)
    assert [c.isChecked() for c in panel.group_checks] == [False, True, True]
    assert (
        panel.scope.currentIndex() == 0
        and panel.padding.value() == 0
        and panel.gap.value() == 0
    )
    assert panel.bounds == {"Regular": (-240, 760, 6), "Bold": (-240, 760, 6)}
    assert [r[0] for r in table_rows(panel.grid)] == [
        "Regular · hhea ascender", "Regular · hhea descender", "Regular · hhea line gap",
        "Regular · Win ascent", "Regular · Win descent"]  # fmt: skip
    assert [r[2] for r in table_rows(panel.grid)] == ["760", "-240", "0", "760", "240"]


def test_calculate_when_all_masters_padding_and_typo_then_one_labelled_font_info_write(
    opened,
):
    app = opened()
    panel = calculate_tab(app)
    panel.scope.setCurrentIndex(1)
    panel.padding.setValue(10)
    panel.group_checks[0].setChecked(True)
    assert len(panel.plan) == 16 and panel.plan[0] == (
        "Regular",
        "openTypeOS2TypoAscender",
        0,
        770,
    )
    apply_button(panel).click()
    label, plan = app.info[0]
    assert (
        label == "Vertical Metrics: calculate metrics of Regular, Bold"
        and len(plan) == 16
    )
    assert (
        app.pkg.font_info["Bold"]["openTypeOS2WinDescent"] == 250
        and app.history.calls == []
    )
    assert (
        app.tool.status == "Applied 12 metric fields"
    )  # the 4 line gaps stay 0


def test_calculate_when_bounds_exceed_limits_then_refused_and_kept(opened):
    app = opened()
    panel = calculate_tab(app)
    panel.padding.setValue(2000)
    assert panel.plan and panel.plan[0][3] == 2760
    panel.bounds = {"Regular": (-32000.0, 760.0, 1)}
    panel.show_plan_slot = None
    panel.padding.setValue(1999)
    assert "Bounds exceed signed 16-bit typo/hhea limits." in app.tool.status
    assert panel.bounds  # the refusal keeps the captured bounds
    panel.bounds = {}
    panel.run(panel.apply)
    assert "Nothing to change." in app.tool.status and app.info == []


def test_calculate_when_another_font_is_current_then_glyph_records_refuses(
    opened, monkeypatch
):
    app = opened()
    calculate = importlib.import_module(f"{PKG}.calculate")
    monkeypatch.setattr(calculate, "current_package", lambda expected=None: NS(id=99))
    calculate_tab(app)
    app.tool.reload()
    assert (
        "Activate the original font and reopen this tool."
        in app.panels["Calculate"].subtitle.text()
    )


def test_reporter_when_compared_then_reads_every_open_font_and_writes_nothing(opened):
    app = opened()
    panel = calculate_tab(app)
    buttons = [
        b
        for b in tab_buttons(panel, type(apply_button(panel)))
        if b.text() == "Compare open fonts"
    ]
    buttons[0].click()
    assert panel.report.toPlainText() == "typoAscender 750 …"
    assert panel.report_status.text() == "2 fonts, 3 masters"
    assert app.writes == [] and font_writes(app) == [] and app.history.calls == []


def test_calculate_when_no_font_then_says_so(opened):
    app = opened()
    app.shell.package = lambda: None
    app.tool.reload()
    panel = calculate_tab(app)
    assert panel.status.text() == "Open a font first." and panel.plan == []
    panel.clear()
    assert panel.bounds == {}


# Zones ---------------------------------------------------------------------------------
def test_zones_when_opened_then_current_master_zones_and_nothing_pending(opened):
    app = opened()
    panel = app.panels["Zones"]
    assert table_rows(panel.grid) == [
        ("Top", "500", "8", "x-height"),
        ("Bottom", "0", "12", "baseline"),
    ]
    assert (
        panel.status.text() == "Regular: 2 zones"
        and not apply_button(panel).isEnabled()
    )


def test_zones_when_overshoots_all_masters_then_staged_listed_and_one_labelled_write(
    opened,
):
    app = opened()
    panel = app.panels["Zones"]
    panel.scope.setCurrentIndex(1)
    panel.overshoots()
    rows = table_rows(panel.suggested)
    assert rows[0] == ("Regular", "baseline", "0", "-12", "baseline at 0, width 12")
    assert rows[1] == ("Regular", "x-height", "500", "+10", "x-height at 500, width 8")
    assert rows[2] == ("Regular", "caps", "700", "+12", "nothing: added")
    assert (
        rows[5][4] == "nothing: added" and rows[5][2] == "703"
    )  # Bold H tops out at 703
    assert app.tool.status == "6 suggested zones"
    assert panel.editor.pending() == ("Regular", "Bold")
    apply_button(panel).click()
    kind, title, masters, after = app.writes[-1]
    assert (kind, title, masters) == (
        "zones",
        "Vertical Metrics: set zones of Regular, Bold",
        ["Regular", "Bold"],
    )
    xheight = next(z for z in after[0].top if z.name == "x-height")
    assert (xheight.width, xheight.origin.metadata) == (
        10,
        b"tags-and-lock",
    )  # tags and lock kept
    assert app.history.calls == [] and app.tool.status == "Wrote 6 zones in 2 masters"
    assert panel.editor.pending() == ()


def test_zones_when_glyph_changed_after_preview_then_refused(opened):
    app = opened()
    panel = app.panels["Zones"]
    panel.overshoots()
    app.pkg.glyphs["o"].layers["Regular"].span = (-11, 511)
    apply_button(panel).click()
    assert "H, O, x or o changed since the preview; press Refresh." in app.tool.status
    assert [w for w in app.writes if w[0] == "zones"] == [] and not panel.locked


def test_zones_when_already_matching_or_unmeasured_then_said(opened):
    app = opened()
    panel = app.panels["Zones"]
    panel.overshoots()
    apply_button(panel).click()
    panel.overshoots()
    assert app.tool.status == "3 suggested zones · the zones already match"
    del app.pkg.glyphs["o"]
    app.pkg.glyphs["O"].layers["Regular"].span = "broken"
    panel.extent_error = None
    app.found.extent.vertical_extent = lambda layer: (_ for _ in ()).throw(ValueError("bad topology")) \
        if layer.span == "broken" else layer.span  # fmt: skip
    panel.overshoots()
    assert "not measured: O in Regular (bad topology), baseline in Regular, x-height in Regular, caps in Regular" \
        in app.tool.status  # fmt: skip


def test_zones_when_row_refused_then_stages_kept_and_unlocked(opened):
    app = opened()
    panel = app.panels["Zones"]
    panel.add("Top")
    assert panel.editor.pending() == ("Regular",) and panel.grid.count() == 3
    app.found.zone_native.fail = app.found.zone_native.RowRefusal(
        "Give every zone a name."
    )
    apply_button(panel).click()
    assert "Give every zone a name." in app.tool.status and not panel.locked
    assert panel.editor.pending() == ("Regular",)
    app.found.zone_native.fail = ValueError(app.found.font_history.WINDOW_TEXT)
    apply_button(panel).click()
    assert not panel.locked


def test_zones_when_write_fails_unknown_then_locked_until_reopen(opened):
    app = opened()
    panel = app.panels["Zones"]
    panel.add("Bottom")
    app.found.zone_native.fail = RuntimeError("native write failed")
    apply_button(panel).click()
    assert panel.locked and "native write failed" in app.tool.status
    app.tool.reload()
    assert (
        "Zones may be partly written" in panel.subtitle.text() and panel.editor is None
    )
    panel.run(panel.add_top if hasattr(panel, "add_top") else lambda: panel.add("Top"))
    assert "Zones may be partly written" in app.tool.status


def test_zones_when_other_value_error_then_locked(opened):
    app = opened()
    panel = app.panels["Zones"]
    panel.add("Top")
    app.found.zone_native.fail = ValueError("Read-back differs")
    apply_button(panel).click()
    assert panel.locked


def test_zones_when_result_differs_then_locked(opened, monkeypatch):
    app = opened()
    panel = app.panels["Zones"]
    panel.add("Top")
    monkeypatch.setattr(
        app.found.zone_native, "apply", lambda before, changes, title: before
    )
    apply_button(panel).click()
    assert panel.locked and "differs from the complete plan" in app.tool.status


def test_zones_when_cells_edited_switched_removed_and_suggested_then_staged_per_master(
    opened,
):
    app = opened()
    panel = app.panels["Zones"]
    panel.grid.set_cell(0, 2, "abc")
    assert not apply_button(panel).isEnabled() and app.tool.status.startswith(
        "Vertical Metrics & Zones:"
    )
    assert panel.editor.rows("Regular")[0][2] == 8.0  # previous stage kept
    panel.grid.set_cell(0, 2, "14")
    assert panel.editor.pending() == ("Regular",)
    panel.master.setCurrentIndex(1)
    assert panel.current == "Bold" and panel.status.text().startswith(
        "Bold: 2 zones · unsaved: Regular"
    )
    panel.grid.select(0)
    panel.remove()
    assert panel.grid.count() == 1
    panel.suggest()
    assert panel.editor.pending() == ("Regular", "Bold")
    panel.master.setCurrentIndex(0)
    assert panel.grid.cell(0, 2) == "14"


def test_zones_when_no_font_then_cleared_and_refused(opened):
    app = opened()
    app.shell.package = lambda: None
    app.tool.reload()
    panel = app.panels["Zones"]
    assert panel.grid.count() == 0 and panel.editor is None
    panel.run(panel.apply)
    assert "Open a font first." in app.tool.status
    panel.editor = panel.editor  # still None
    with pytest.raises(ValueError, match="Open a font first."):
        panel.chosen_masters()


def test_zones_when_plan_empty_then_nothing_to_change(opened):
    app = opened()
    panel = app.panels["Zones"]
    panel.run(panel.apply)
    assert "Nothing to change." in app.tool.status and app.writes == []


def test_unchanged_when_refusal_kinds_then_classified(studio_qt):  # noqa: F811
    zones = importlib.import_module(f"{PKG}.zones")
    found = fake_backends(Package([]), [])
    assert zones.unchanged(found.zone_native.RowRefusal("x"), found)
    assert zones.unchanged(
        found.font_history.RolledBackError("t", RuntimeError("x")), found
    )
    assert zones.unchanged(ValueError(found.font_history.THREAD_TEXT), found)
    assert not zones.unchanged(ValueError("other"), found)


# Italic angle ---------------------------------------------------------------------------
def test_angle_when_edited_then_gauge_status_and_one_labelled_write(opened):
    app = opened()
    panel = app.panels["Italic angle"]
    assert (
        panel.view.item(0, 0).text() == "Regular  (current)"
        and panel.view.item(1, 0).text() == "Bold"
    )
    assert (
        panel.status.text() == "Edit an angle to change it"
        and not apply_button(panel).isEnabled()
    )
    from PythonQt import QtCore

    assert not panel.view.item(0, 0).flags() & QtCore.Qt.ItemIsEditable
    box = panel.spins["Regular"]
    assert box.statusTip() == panel.view.item(0, 0).statusTip()
    assert (box.minimum(), box.maximum(), box.decimals(), box.suffix()) == (
        -45.0,
        45.0,
        1,
        "°",
    )
    app.shell.tabs.setCurrentWidget(panel.widget)
    box.setValue(-8.5)
    assert app.shell.apply_button.isEnabled()
    assert panel.status.text() == "1 master changed" and panel.gauge.angles == [
        ("Regular", -8.5),
        ("Bold", -12.0),
    ]
    apply_button(panel).click()
    assert app.writes == [
        ("angles", "Vertical Metrics: set italic angle of Regular", {"Regular": -8.5})
    ]
    assert app.history.calls == [] and app.pkg.angles["Regular"] == -8.5
    assert app.tool.status == "Set the italic angle of 1 master"


def test_angle_when_stale_or_nothing_then_refused(opened):
    app = opened()
    panel = app.panels["Italic angle"]
    panel.run(panel.apply)
    assert "Nothing to change." in app.tool.status
    panel.spins["Bold"].setValue(-10)
    app.pkg.angles["Bold"] = -11.0
    apply_button(panel).click()
    assert (
        "Source angles or masters changed; refresh this tool." in app.tool.status
        and app.writes == []
    )
    assert panel.snapshot is None and not panel.gauge.angles


def test_angle_when_no_font_then_cleared(opened):
    app = opened()
    app.shell.package = lambda: None
    app.tool.reload()
    panel = app.panels["Italic angle"]
    assert (
        panel.view.rowCount() == 0
        and panel.pending() == []
        and panel.gauge.angles == []
    )


# Diagram and Nodes Near Zones ------------------------------------------------------------
def test_diagram_when_painted_then_reads_every_master_and_writes_nothing(opened):
    app = opened()
    panel = app.panels["Diagram"]
    assert (
        sorted(panel.metrics) == ["Bold", "Regular"]
        and panel.metrics["Bold"]["capsHeight"] == 710.0
    )
    assert [s[0] for s in panel.samples["Regular"]] == [
        "H",
        "x",
        "b",
        "p",
    ] and panel.sample_width == 2000
    panel.diagram.resize(600, 300)
    panel.diagram.grab()
    assert panel.diagram.paint_error == ""
    assert panel.diagram.minimumWidth() > 0 and panel.diagram.minimumHeight() > 0
    diagram = importlib.import_module(f"{PKG}.diagram")
    pythonqt = type("PythonQtDiagram", (diagram.Diagram,), {"width": property(lambda s: 600),
                                                           "height": property(lambda s: 300),
                                                           "palette": property(lambda s: s.__class__.__mro__[2].palette(s))})  # fmt: skip
    view = pythonqt(panel)
    view.resize(600, 300)
    view.grab()
    assert view.paint_error == ""
    assert "4 of 4 sample glyphs" in panel.subtitle.text()
    assert app.writes == [] and font_writes(app) == [] and app.history.calls == []


def test_diagram_when_sample_missing_then_noted(opened):
    app = opened()
    app.pkg.glyphs["b"].isNull = True
    app.pkg.glyphs["p"].layers.pop("Bold")
    app.tool.reload()
    panel = app.panels["Diagram"]
    assert panel.notes.text() == "b: not in this font · p: no layer in Bold"
    assert "3 of 4 sample glyphs" in panel.subtitle.text()


def test_nodes_when_scanned_then_near_misses_default_tolerance_and_preview(opened):
    app = opened(selection=())
    panel = app.panels["Diagram"]
    assert panel.scope.currentIndex() == 0  # empty selection falls back on every scan
    assert panel.tolerance.value() == 4 and panel.tolerance.suffix() == " units"
    assert table_rows(panel.grid) == [("O · Bold", "cap height 710", "400, 712", "712", "+2"),
                                      ("O · Bold", "cap height 710", "0, 712", "712", "+2")]  # fmt: skip
    assert app.writes == [] and font_writes(app) == [] and app.history.calls == []
    panel.grid.select(0)
    assert app.preview.calls[-2:] == [("set_text", "/O"), ("set_layer", "Bold")]


def test_nodes_when_tolerance_and_selection_change_then_rescanned_and_selected(opened):
    app = opened(selection=("x",))
    panel = app.panels["Diagram"]
    assert panel.scope.currentIndex() == 0 and panel.grid.count() == 0
    assert panel.status.text().startswith("1 glyph × 2 masters checked")
    panel.scope.setCurrentIndex(1)
    panel.tolerance.setValue(1)
    assert panel.status.text().endswith("0 near misses in 0 glyphs")
    panel.tolerance.setValue(10)
    assert panel.grid.count() >= 1
    panel.select_button.click()
    names = list(dict.fromkeys(r[0] for r in panel.rows))
    assert (
        app.selected == [(names, 7)]
        and len(names) > 1
        and app.tool.status == f"Selected {len(names)} glyphs"
    )
    panel.grid.select(0)
    panel.select_button.click()
    assert app.selected[-1] == ([panel.rows[0][0]], 7)
    assert app.writes == [] and font_writes(app) == []


def test_nodes_when_font_switched_then_select_refused(opened, monkeypatch):
    app = opened(selection=())
    panel = app.panels["Diagram"]
    diagram = importlib.import_module(f"{PKG}.diagram")
    monkeypatch.setattr(diagram, "current_package", lambda expected=None: NS(id=8))
    panel.select_button.click()
    assert (
        "The active font changed. Refresh the report." in app.tool.status
        and app.selected == []
    )
    panel.package_id = None
    panel.run(panel.select_rows)
    assert "Refresh the report before selecting glyphs." in app.tool.status


def test_nodes_when_component_shape_then_skipped(studio_qt):  # noqa: F811
    diagram = importlib.import_module(f"{PKG}.diagram")
    layer = NS(shapes=[Shape([(0, 3)], component="acute"), Shape([(1, 2)])])
    assert diagram.on_curve_points(layer) == [(1.0, 2.0)]


def test_diagram_when_no_font_then_cleared(opened):
    app = opened()
    app.shell.package = lambda: None
    app.tool.reload()
    panel = app.panels["Diagram"]
    assert (
        panel.masters == []
        and panel.grid.count() == 0
        and not panel.select_button.isEnabled()
    )
    panel.rescan()
    assert panel.rows == []


# Demo ---------------------------------------------------------------------------------
def test_demo_when_run_then_opens_or_reports_error(monkeypatch):
    import runpy
    from pathlib import Path

    import fontlabapp
    import fontlabapp.qt.dialogs as dialogs
    import fontlabapp.studios.vertical_metrics as vm

    path = (
        Path(__file__).resolve().parents[1]
        / "examples/demos"
        / "Metrics"
        / "Vertical Metrics & Zones Demo.py"
    )
    opened_with = []
    monkeypatch.setattr(vm, "show", lambda: opened_with.append(True))
    runpy.run_path(str(path), run_name="__main__")
    runpy.run_path(str(path), run_name="imported")
    assert opened_with == [True]
    said = []
    monkeypatch.setattr(
        vm, "show", lambda: (_ for _ in ()).throw(RuntimeError("no font"))
    )
    monkeypatch.setattr(
        dialogs, "run_standard_message_box", lambda *a: said.append(a[3])
    )
    qt = NS(QtGui=NS(QMessageBox=NS(Ok=1)))
    stub_natives(
        monkeypatch,
        fontlabapp,
        lambda name: qt if name == "PythonQt" else NS(MainWindow=lambda: None),
    )
    runpy.run_path(str(path), run_name="__main__")
    assert said == ["Vertical Metrics & Zones did not open: no font"]


@pytest.mark.parametrize(
    "entry,title,titles",
    [
        ("show_font_metrics", "Font Metrics", ("Metrics table", "Calculate")),
        (
            "show_vertical_metrics",
            "Vertical Metrics",
            (
                "Metrics table",
                "Calculate",
                "Zones",
                "Italic angle",
                "Diagram",
                "Overview",
            ),
        ),
    ],
)
def test_wp03_profiles_when_opened_then_only_mapped_tabs(
    studio_qt, entry, title, titles
):  # noqa: F811 - imported fixture
    app = importlib.import_module("fontlabapp.studios.vertical_metrics.app")
    shell = getattr(app, entry)(package=lambda: None, font=lambda: None)
    studio_qt.owned.append(shell)
    assert shell.title == title
    assert tuple(shell.tabs.tabText(i) for i in range(shell.tabs.count())) == titles


def test_wp03_master_table_sort_keeps_edit_and_selection_identity(studio_qt):  # noqa: F811 - imported fixture
    from PythonQt import QtCore, QtGui

    shared = importlib.import_module("fontlabapp.studios.vertical_metrics._shared")
    owner = QtGui.QWidget()
    chosen = []
    grid = shared.MasterTable(
        owner,
        QtGui.QVBoxLayout(owner),
        ["Master", "Value"],
        editable=(1,),
        chosen=chosen.append,
    )
    grid.set_rows([("Regular", "900"), ("Bold", "1000")])
    assert grid.view.isSortingEnabled()
    grid.view.sortItems(1, QtCore.Qt.DescendingOrder)
    assert grid.view.item(0, 0).text() == "Bold"
    grid.view.item(0, 1).setText("1100")
    assert grid.cell(1, 1) == "1100" and grid.cell(0, 1) == "900"
    grid.select(1)
    assert grid.selected() == [1] and chosen[-1] == "Bold"
    grid.set_rows([("Regular", "900"), ("Bold", "1100")])
    assert grid.selected() == [1]
    owner.close()


@pytest.mark.parametrize(
    "module,class_name,plan_name,write_name,plan",
    [
        (
            "table",
            "MetricsTablePanel",
            "changes",
            "write_changes",
            [("Regular", "ascender", 800, 810)],
        ),
        (
            "calculate",
            "CalculatePanel",
            "plan",
            "write_font_info",
            [("Regular", "openTypeHheaAscender", 800, 810)],
        ),
    ],
)
def test_wp03_successful_write_disclosed_after_refresh_failure(
    studio_qt, monkeypatch, module, class_name, plan_name, write_name, plan
):  # noqa: F811 - imported fixture
    loaded = importlib.import_module("fontlabapp.studios.vertical_metrics." + module)
    messages = []
    panel = object.__new__(getattr(loaded, class_name))
    setattr(panel, plan_name, plan)

    def fail():
        raise ValueError("reopen original font")

    panel.tool = NS(
        package=NS(master="Regular"),
        current="Regular",
        reload=fail,
        say=messages.append,
    )
    monkeypatch.setattr(
        loaded,
        write_name,
        lambda *args, **kwargs: {"changed": 1, "pending_note": "Queued updates"},
    )
    if module == "calculate":
        panel.current = "Regular"
        panel.master_names = panel.tool.package.masters = ["Regular"]
        panel.bounds = {"Regular": (-240, 760, 6)}
        monkeypatch.setattr(loaded, "scan_bounds", lambda package: panel.bounds)
    panel.apply()
    assert "1 metric field" in messages[-1]
    assert "reopen original font" in messages[-1] and "Queued updates" in messages[-1]


def test_wp03_metrics_bottom_preview_retains_invalid_draft(studio_qt, monkeypatch):  # noqa: F811 - imported fixture
    app = importlib.import_module("fontlabapp.studios.vertical_metrics.app")
    shell = app.show_font_metrics(package=lambda: None, font=lambda: None)
    studio_qt.owned.append(shell)
    panel = shell.kerning_tool.views[0].__self__
    panel.values = [("Regular", [800, -200, 500, 700])]
    panel.grid.set_rows([("Regular", "800", "-200", "500", "700")])
    panel.grid.set_cell(0, 1, "bad")
    shell.refresh_button.click()
    assert "Apply or revert" in shell.status.text()
    shell.preview_button.click()
    assert "enter numbers only" in shell.status.text()
    assert panel.grid.cell(0, 1) == "bad"


def test_wp03_metrics_bottom_apply_uses_sorted_master_identity(opened):
    from PythonQt import QtCore

    app = opened()
    panel = app.panels["Metrics table"]
    app.shell.tabs.setCurrentIndex(0)
    panel.grid.view.sortItems(0, QtCore.Qt.AscendingOrder)
    assert panel.grid.view.item(0, 0).text() == "Bold"
    panel.grid.view.item(0, 4).setText("720")
    assert app.shell.apply_button.isEnabled()
    app.shell.preview_button.click()
    assert app.writes == []
    app.shell.apply_button.click()
    assert app.writes[-1] == (
        "master metrics",
        "Vertical Metrics: set metrics of Bold",
        {"Bold": {"capHeight": 720.0}},
    )


def test_wp03_master_table_duplicate_keys_keep_occurrence_selection(studio_qt):  # noqa: F811 - imported fixture
    from PythonQt import QtCore, QtGui

    shared = importlib.import_module("fontlabapp.studios.vertical_metrics._shared")
    owner = QtGui.QWidget()
    grid = shared.MasterTable(owner, QtGui.QVBoxLayout(owner), ["Kind", "Value"])
    grid.set_rows([("Top", "700"), ("Top", "500")])
    grid.view.sortItems(1, QtCore.Qt.AscendingOrder)
    grid.select(0)
    grid.set_rows([("Top", "700"), ("Top", "500")])
    assert grid.selected() == [0]
    owner.close()


def test_wp03_metrics_selected_diagram_preserves_labels_cleanup_and_errors(
    opened, monkeypatch
):
    from unittest.mock import MagicMock

    app = opened()
    panel = app.panels["Metrics table"]
    painter = MagicMock()
    module = importlib.import_module(f"{PKG}.diagram")
    monkeypatch.setattr(module.QtGui, "QPainter", lambda *args: painter)
    panel.grid.select(1)
    panel.diagram.paintEvent(None)
    texts = [call.args[-1] for call in painter.drawText.call_args_list]
    assert "Ascender 760" in texts and "Baseline 0" in texts and "Bold master" in texts
    labels = [call.args[0].y() for call in painter.drawText.call_args_list]
    assert all(b - a >= module.LABEL_GAP for a, b in zip(labels, labels[1:]))
    assert labels[-1] < panel.diagram.height()
    assert painter.drawLine.call_count == 5 and painter.fillRect.call_count == 1
    painter.end.assert_called_once()
    assert panel.diagram.paint_error == ""
    panel.grid.set_cell(1, 1, "bad")
    panel.diagram.paintEvent(None)
    assert "ValueError" in panel.diagram.paint_error
    assert panel.status.text() == "Check the values in the metrics table."
    assert painter.end.call_count == 2
    panel.clear()
    painter.reset_mock()
    panel.diagram.paintEvent(None)
    assert not painter.drawText.called
    painter.end.assert_called_once()


def test_wp03_calculate_changed_master_refuses_before_writer(opened):
    app = opened()
    panel = calculate_tab(app)
    assert panel.plan
    app.pkg.master = "Bold"
    app.shell.apply_button.click()
    assert "Master changed" in app.shell.status.text()
    assert not panel.plan and not apply_button(panel).isEnabled()
    assert font_writes(app) == []


def test_wp03_vertical_profile_diagram_refresh_and_owned_close(studio_qt):  # noqa: F811 - imported fixture
    app = importlib.import_module(f"{PKG}.app")
    shell = app.show_vertical_metrics(package=lambda: None, font=lambda: None)
    studio_qt.owned.append(shell)
    shell.tabs.setCurrentIndex(app.register_tabs().index("Diagram"))
    panel = next(
        view.__self__
        for view in shell.kerning_tool.views
        if view.__self__.__class__.__name__ == "DiagramPanel"
    )
    panel.subtitle.setText("Stale preview")
    shell.refresh_button.click()
    assert panel.subtitle.text() == "Open a font first."
    assert shell.connections
    shell.close_button.click()
    assert shell._close_complete and shell._delete_scheduled
    assert shell.connections == [] and not shell.widget.isVisible()


def test_report_when_opened_and_refreshed_then_replaces_or_clears_comparison(opened):
    app = opened()
    panel = calculate_tab(app)
    assert panel.report.toPlainText() == "typoAscender 750 …"
    app.shell.tabs.setCurrentWidget(app.panels["Zones"].widget)
    app.found.reporter.model.render = lambda report: "on entry"
    app.shell.tabs.setCurrentWidget(panel.widget)
    assert panel.report.toPlainText() == "on entry"
    revert(panel)
    app.found.reporter.model.render = lambda report: "different"
    app.shell.refresh_button.click()
    assert panel.report.toPlainText() == "different"

    def stale():
        raise ValueError("Open fonts changed")

    revert(panel)
    app.found.reporter.native.capture = stale
    app.shell.refresh_button.click()
    assert not panel.report.toPlainText()
    assert "Open fonts changed" in panel.report_status.text()
    assert panel.plan and not app.writes


def test_calculate_when_bounds_changed_then_refuse_stale_preview(opened):
    app = opened()
    panel = calculate_tab(app)
    app.pkg.glyphs["H"].layers["Regular"].boundingBox.high = 991
    apply_button(panel).click()
    assert not app.info and not panel.plan and not panel.can_apply
    assert "refresh" in app.tool.status.lower()


def test_gauge_when_source_changes_before_draw_then_invalidate_and_recover(opened):
    app = opened()
    panel = app.panels["Italic angle"]
    panel.spins["Bold"].setValue(-10)
    app.pkg.angles.update(Regular=-1, Bold=-11)
    with pytest.raises(ValueError, match="changed"):
        panel.gauge.before_draw()
    assert not panel.gauge.angles and not panel.snapshot
    assert not apply_button(panel).isEnabled()
    app.shell.refresh_button.click()
    assert panel.gauge.angles[-1] == ("Bold", -11)
    assert not app.writes


def test_vertical_tables_when_wide_then_numbers_stay_beside_names(opened):
    app = opened()
    for panel in app.panels.values():
        for name in ("grid", "dry"):
            table = getattr(panel, name, None)
            if table is not None:
                assert not table.view.horizontalHeader().stretchLastSection()
    assert not app.panels["Italic angle"].view.horizontalHeader().stretchLastSection()


def test_diagram_when_nine_masters_then_readable_names_and_exact_guide_endpoints(
    opened,
):
    from PythonQt import QtGui

    app = opened()
    panel = app.panels["Diagram"]
    app.pkg.masters = [f"Very Long Expanded Extra Bold Italic {i}" for i in range(9)]
    for i, master in enumerate(app.pkg.masters):
        app.pkg.values[master] = dict(app.pkg.values["Regular"], ascender_value=701 + i)
        for glyph in app.pkg.glyphs.values():
            glyph.layers[master] = glyph.layers["Regular"]
    panel.refresh()
    view = panel.diagram
    assert (
        view.minimumWidth()
        >= 9 * QtGui.QFontMetrics(view.font()).boundingRect(app.pkg.masters[-1]).width()
    )
    assert panel.scroll.widget() is view
    app.shell.tabs.setCurrentWidget(panel.widget)
    QtGui.QApplication.processEvents()
    assert panel.scroll.viewport().height() >= view.minimumHeight()

    guides, labels, outlines = [], [], []

    class Painter(QtGui.QPainter):
        def drawLine(self, start, end):
            guides.append((self.transform().map(start), self.transform().map(end)))
            super().drawLine(start, end)

        def drawText(self, rect, flags, text):
            labels.append((text, self.transform().mapRect(rect)))
            super().drawText(rect, flags, text)

        def drawPath(self, path):
            outlines.append(self.transform().map(path).boundingRect())
            super().drawPath(path)

    image = QtGui.QImage(view.minimumSize(), QtGui.QImage.Format_ARGB32)
    painter = Painter(image)
    try:
        view.draw(painter, image.width(), image.height())
    finally:
        assert painter.end()
    titles = [rect for text, rect in labels if text in app.pkg.masters]
    assert len(titles) == 9
    assert all(a.right() <= b.left() for a, b in zip(titles, titles[1:]))
    assert len(guides) == 90 and len(outlines) == 36
    for i in range(9):
        ruler = labels[i * 6 + 1 : i * 6 + 6]
        assert [text for text, rect in ruler] == [
            f"Ascender {701 + i}",
            "Cap height 700",
            "x-height 500",
            "Baseline 0",
            "Descender -250",
        ]
        centers = [rect.center().y() for text, rect in ruler]
        assert all(b - a >= 15.99 for a, b in zip(centers, centers[1:]))
        lines = guides[i * 10 : i * 10 + 10]
        for center, (start, end), (label, tip) in zip(
            centers, lines[::2], lines[1::2], strict=True
        ):
            assert center == pytest.approx(label.y())
            assert tip == start and start.y() == end.y()
        cap, small = outlines[i * 4 : i * 4 + 2]
        assert cap.top() == pytest.approx(lines[2][0].y())
        assert small.top() == pytest.approx(lines[4][0].y())
        assert cap.bottom() == pytest.approx(lines[6][0].y())


def test_calculate_when_master_changes_then_refresh_targets_new_master(opened):
    app = opened()
    panel = calculate_tab(app)
    app.pkg.master = "Bold"
    apply_button(panel).click()
    assert not app.info
    app.shell.refresh_button.click()
    assert {row[0] for row in panel.plan} == {"Bold"}
    assert "Bold" in panel.scope.itemText(0)
    apply_button(panel).click()
    assert {row[0] for row in app.info[0][1]} == {"Bold"}


def test_calculate_when_empty_master_added_then_all_masters_plan_expires(opened):
    app = opened()
    panel = calculate_tab(app)
    panel.scope.setCurrentIndex(1)
    app.pkg.masters.append("Light")
    apply_button(panel).click()
    assert not app.info and not panel.can_apply and not panel.plan


def test_metrics_table_when_opened_then_masters_keep_font_order(opened):
    app = opened()
    table = app.panels["Metrics table"].grid
    masters = [str(name) for name in app.pkg.masters]
    assert masters != sorted(masters), "the fixture must not be A to Z already"
    shown = [table.view.item(r, 0).text() for r in range(table.count())]
    assert shown == masters
    table.view.sortByColumn(0, table.view.horizontalHeader().sortIndicatorOrder())
    assert [table.view.item(r, 0).text() for r in range(table.count())] == sorted(masters)


@pytest.mark.parametrize("failure", ["capture", "reload"])
def test_zones_when_reload_fails_after_write_then_show_both_results(opened, monkeypatch, failure):
    app = opened()
    panel = app.panels["Zones"]
    panel.overshoots()
    native = app.found.zone_native
    write = native.apply

    def fail(*args):
        raise ValueError("capture failed")

    def apply_then_break(*args):
        result = write(*args)
        if failure == "capture":
            monkeypatch.setattr(native, "capture", fail)
        else:
            monkeypatch.setattr(app.tool, "reload", fail)
        return result

    monkeypatch.setattr(native, "apply", apply_then_break)
    apply_button(panel).click()
    assert len(app.writes) == 1 and app.writes[0][0] == "zones"
    assert "Wrote 3 zones in 1 master" in app.shell.status.text()
    assert "capture failed" in app.shell.status.text()
    assert not app.shell.apply_button.isEnabled()


def test_calculate_when_measuring_and_applying_then_preserve_glyph_note(opened, monkeypatch):
    app = opened()
    glyph = app.pkg.glyphs["H"]
    glyph.note = "Review the crossbar"

    def unsafe_getter(owner):
        owner.note = ""
        return NS(unicodes=[72])

    monkeypatch.setattr(Glyph, "fgGlyph", property(unsafe_getter), raising=False)
    panel = calculate_tab(app)
    assert glyph.note == "Review the crossbar"
    revert(panel)
    app.shell.refresh_button.click()
    apply_button(panel).click()
    assert app.info and glyph.note == "Review the crossbar"


def test_calculate_exported_glyph_records_keeps_deadline_and_secondary_codes(opened, monkeypatch):
    app = opened()
    calculate = importlib.import_module(f"{PKG}.calculate")
    records = calculate._records
    monkeypatch.setattr(records, "current_package", lambda: app.pkg)
    monkeypatch.setattr(sys.modules["FL"].fl, "font", [NS(name="H")])
    font = NS(glyphs=[NS(name="H", unicodes=[72, 0xFF28])])
    monkeypatch.setattr(sys.modules["fontlab"], "CurrentFont", lambda: font)
    with pytest.raises(ValueError, match="too large"):
        calculate.glyph_records(app.pkg, deadline=-1)
    assert calculate.glyph_records(app.pkg) == [("H", [72, 0xFF28])]
    assert calculate.glyph_records(app.pkg, deadline=calculate.time.monotonic() + 10) == [
        ("H", [72, 0xFF28])
    ]


@pytest.mark.parametrize("limit", [10, 1010], ids=["legacy", "encodings"])
def test_calculate_glyph_records_stops_mid_scan(opened, monkeypatch, limit):
    app = opened()
    calculate = importlib.import_module(f"{PKG}.calculate")
    monkeypatch.setattr(calculate._records, "current_package", lambda: app.pkg)
    reads = []

    class LegacyGlyph:
        @property
        def name(self):
            reads.append(self)
            return "H"

    class EncodedGlyph(LegacyGlyph):
        unicodes = [72, 0xFF28]

    monkeypatch.setattr(sys.modules["FL"].fl, "font", [LegacyGlyph() for _ in range(1000)])
    font = NS(glyphs=[EncodedGlyph() for _ in range(1000)])
    monkeypatch.setattr(sys.modules["fontlab"], "CurrentFont", lambda: font)
    monkeypatch.setattr(calculate, "time", NS(monotonic=lambda: len(reads)))
    with pytest.raises(ValueError, match="too large"):
        calculate.glyph_records(app.pkg, deadline=limit - 0.5)
    assert len(reads) == limit


def test_calculate_when_only_opened_then_other_tabs_can_apply(opened):
    app = opened()
    panel = calculate_tab(app)
    app.shell.preview_button.click()
    assert app.shell.apply_button.isEnabled() and not panel.dirty()
    metrics = app.panels["Metrics table"]
    metrics.grid.set_cell(0, 1, "753")
    apply_button(metrics).click()
    assert [w[0] for w in app.writes if w[0] != "font window"] == ["master metrics"]


def test_calculate_when_control_changed_then_dirty_until_reverted(opened):
    app = opened()
    panel = calculate_tab(app)
    for change in (
        lambda: panel.scope.setCurrentIndex(1),
        lambda: panel.padding.setValue(3),
        lambda: panel.gap.setValue(4),
        lambda: panel.group_checks[0].setChecked(True),
    ):
        change()
        assert panel.dirty()
        revert(panel)
        assert not panel.dirty()
        app.shell.refresh_button.click()
        assert panel.can_apply and not panel.dirty()


def test_calculate_when_controls_set_back_then_no_draft(opened):
    app = opened()
    panel = calculate_tab(app)
    for change, back in (
        (lambda: panel.scope.setCurrentIndex(1), lambda: panel.scope.setCurrentIndex(0)),
        (lambda: panel.padding.setValue(3), lambda: panel.padding.setValue(0)),
        (lambda: panel.gap.setValue(4), lambda: panel.gap.setValue(0)),
        (
            lambda: panel.group_checks[0].setChecked(True),
            lambda: panel.group_checks[0].setChecked(False),
        ),
    ):
        change()
        assert panel.dirty()
        back()
        assert panel.can_apply and not panel.dirty()


def other_font(app):
    def package():
        raise ValueError("The original font is no longer current; reopen this tool.")

    original, app.shell.package = app.shell.package, package
    return original


def test_angle_when_other_font_is_painted_then_keeps_typed_angles_until_return(opened):
    app = opened()
    panel = app.panels["Italic angle"]
    assert apply_button(panel) is app.shell.apply_button
    panel.spins["Bold"].setValue(-10)
    original = other_font(app)
    panel.gauge.before_draw()
    assert panel.spins["Bold"].value() == -10 and panel.view.rowCount() == 2
    assert "no longer current" in panel.status.text()
    app.shell.apply_button.click()
    assert not app.writes and "no longer current" in app.shell.status.text()
    app.shell.refresh_button.click()
    assert panel.spins["Bold"].value() == -10, "Refresh must not discard the typed angle"
    panel.spins["Regular"].setValue(-2)
    app.shell.package = original
    app.shell.preview_button.click()  # no repaint
    assert app.shell.apply_button.isEnabled()
    assert panel.status.text() == "2 masters changed"
    assert "no longer current" not in app.shell.status.text()
    assert panel.gauge.angles == [("Regular", -2.0), ("Bold", -10.0)]


def test_angle_when_typed_under_another_font_then_applies_after_return(opened):
    app = opened()
    panel = app.panels["Italic angle"]
    apply = apply_button(panel)
    original = other_font(app)
    panel.spins["Bold"].setValue(-10)
    assert "no longer current" in panel.status.text()
    app.shell.package = original
    apply.click()
    assert [w[2] for w in app.writes] == [{"Bold": -10.0}]


@pytest.mark.parametrize("step", ["apply", "preview", "refresh", "type", "revert"])
def test_angle_when_back_on_master_without_repaint_then_no_dead_end(opened, step):
    app = opened()
    panel = app.panels["Italic angle"]
    apply = apply_button(panel)
    panel.gauge.before_draw = lambda: pytest.fail("depends on a repaint")
    panel.spins["Bold"].setValue(-10)
    app.pkg.setMaster("Bold")
    apply.click()
    assert not app.writes and "Make Regular" in app.shell.status.text()
    assert "Make Regular" in panel.status.text() and apply.isEnabled()
    app.pkg.setMaster("Regular")
    if step == "apply":
        apply.click()
        assert [w[2] for w in app.writes] == [{"Bold": -10.0}]
    elif step == "preview":
        app.shell.preview_button.click()
    elif step == "refresh":
        app.shell.refresh_button.click()
        assert "before refreshing" in app.shell.status.text()
    elif step == "type":
        panel.spins["Bold"].setValue(-9)
    else:
        revert(panel)
        assert panel.spins["Bold"].value() == -12
    assert "Make Regular" not in app.shell.status.text() + panel.status.text()
    if step in ("preview", "refresh", "type"):
        assert apply.isEnabled() and panel.status.text() == "1 master changed"


@pytest.mark.parametrize("step", ["preview", "refresh"])
def test_angle_when_master_switched_without_repaint_then_actions_say_so(opened, step):
    app = opened()
    panel = app.panels["Italic angle"]
    apply_button(panel)
    panel.spins["Bold"].setValue(-10)
    app.pkg.setMaster("Bold")
    getattr(app.shell, step + "_button").click()
    assert "Make Regular" in panel.status.text()
    assert panel.spins["Bold"].value() == -10


def test_angle_when_apply_finds_changed_angle_then_says_so(opened):
    app = opened()
    panel = app.panels["Italic angle"]
    apply = apply_button(panel)
    panel.spins["Bold"].setValue(-10)
    app.pkg.angles["Regular"] = -1
    apply.click()
    assert not app.writes and panel.snapshot is None and not apply.isEnabled()
    assert "angles or masters changed" in app.shell.status.text()


def test_angle_when_painted_then_reads_no_other_master(opened, monkeypatch):
    app = opened()
    panel = app.panels["Italic angle"]
    monkeypatch.setattr(
        app.found.angles, "capture", lambda package: pytest.fail("read every master")
    )
    panel.gauge.before_draw()
    app.pkg.setMaster("Bold")
    panel.gauge.before_draw()


def test_angle_when_master_switched_then_keeps_typed_angles_until_return(opened):
    app = opened()
    panel = app.panels["Italic angle"]
    apply = apply_button(panel)
    panel.spins["Bold"].setValue(-10)
    app.pkg.setMaster("Bold")
    apply.click()  # no paint yet: Apply checks for itself
    assert not app.writes and panel.spins["Bold"].value() == -10
    assert "Regular" in app.tool.status and apply.isEnabled()
    panel.gauge.before_draw()
    panel.spins["Regular"].setValue(-2)
    assert apply.isEnabled() and "Regular" in panel.status.text()
    app.shell.refresh_button.click()
    assert panel.spins["Bold"].value() == -10
    app.pkg.setMaster("Regular")
    panel.gauge.before_draw()
    assert apply.isEnabled() and panel.status.text() == "2 masters changed"
    app.pkg.setMaster("Bold")
    app.pkg.angles["Bold"] = -11
    with pytest.raises(ValueError, match="changed"):
        panel.gauge.before_draw()
    assert panel.snapshot is None


def test_angle_when_master_switched_without_edits_then_refresh_reads_it(opened):
    app = opened()
    panel = app.panels["Italic angle"]
    apply_button(panel)
    app.pkg.setMaster("Bold")
    panel.gauge.before_draw()
    assert "Refresh" in panel.status.text() and "Regular" not in panel.status.text()
    panel.spins["Bold"].setValue(-10)
    assert "Make Regular the current master" in panel.status.text()
    panel.spins["Bold"].setValue(-12)
    assert "Refresh" in panel.status.text()
    app.shell.refresh_button.click()
    assert panel.view.item(1, 0).text() == "Bold  (current)"
    assert panel.status.text() == "Edit an angle to change it"


def test_angle_when_master_list_changed_then_cleared(opened):
    app = opened()
    panel = app.panels["Italic angle"]
    panel.spins["Bold"].setValue(-10)
    app.pkg.masters = ["Regular"]
    with pytest.raises(ValueError, match="changed"):
        panel.gauge.before_draw()
    assert panel.snapshot is None


def test_angle_when_apply_refused_then_typed_angles_stay(opened, monkeypatch):
    app = opened()
    panel = app.panels["Italic angle"]
    panel.spins["Bold"].setValue(-10)

    def refuse(*args, **kwargs):
        raise ValueError("angle changes were refused")

    monkeypatch.setattr(app.found.angles, "apply", refuse)
    apply_button(panel).click()
    assert "refused" in app.tool.status and not app.writes
    assert panel.spins["Bold"].value() == -10 and panel.pending() == ["Bold"]
    assert app.shell.apply_button.isEnabled()

    def partial(*args, **kwargs):
        app.pkg.angles["Bold"] = -9.0
        raise RuntimeError("partial write")

    monkeypatch.setattr(app.found.angles, "apply", partial)
    apply_button(panel).click()
    assert panel.snapshot is None and not app.shell.apply_button.isEnabled()


@pytest.mark.parametrize("action", ["switch", "add", "merge"])
def test_zones_when_field_invalid_then_refuse_and_name_it(opened, action):
    app = opened()
    panel = app.panels["Zones"]
    name = panel.grid.cell(0, 3)
    panel.grid.set_cell(0, 2, "abc")
    panel.grid.set_cell(1, 1, "-3")
    before = table_rows(panel.grid)
    if action == "switch":
        panel.master.setCurrentIndex(1)
    else:
        from PySide6.QtWidgets import QPushButton

        title = "Add top" if action == "add" else "Merge overshoots"
        buttons = tab_buttons(panel, QPushButton)
        next(b for b in buttons if b.text() == title).click()
    assert table_rows(panel.grid) == before and panel.dirty()
    assert panel.current == panel.master.currentText() == "Regular"
    assert 'Width "abc"' in app.tool.status and name in app.tool.status
    panel.grid.set_cell(0, 2, "14")
    panel.master.setCurrentIndex(1)
    panel.master.setCurrentIndex(0)
    assert panel.grid.cell(0, 2) == "14"
    assert "-3" in {row[1] for row in table_rows(panel.grid)}


def test_zones_when_replaced_from_o_then_old_error_is_gone(opened):
    app = opened()
    panel = app.panels["Zones"]
    panel.grid.set_cell(0, 2, "abc")
    assert "Invalid zone row" in app.tool.status and panel.invalid
    from PySide6.QtWidgets import QPushButton

    buttons = tab_buttons(panel, QPushButton)
    next(b for b in buttons if b.text() == "Replace from o and O").click()
    assert not panel.invalid and "Invalid zone row" not in app.tool.status
    assert "Invalid zone row" not in app.shell.status.text()


@pytest.mark.parametrize("base", ["#ffffff", "#202020"])
def test_nodes_when_listed_then_deviation_colour_follows_the_theme(opened, base):
    from PySide6.QtGui import QColor, QPalette

    app = opened()
    panel = app.panels["Diagram"]
    palette = QPalette(panel.grid.view.palette())
    palette.setColor(QPalette.Base, QColor(base))
    panel.grid.view.setPalette(palette)
    panel.rescan()
    assert panel.rows
    color = panel.grid.view.item(0, 4).foreground().color()
    assert abs(color.lightness() - QColor(base).lightness()) > 80
    assert color.name() == ("#d04040" if base == "#ffffff" else "#ff8585")


def test_vertical_metrics_when_opened_then_fly_areas_and_no_own_apply_or_refresh(opened):
    app = opened()
    tabs = [view.__self__ for view in app.tool.views]
    check_pages(app.shell, tabs, ["process" if type(t).__name__ in ("MetricsTablePanel", "AnglePanel", "OverviewPanel") else "inputs process" for t in tabs])


# What the action bar says ------------------------------------------------------------
def test_zones_when_locked_and_opened_again_then_warning_stays(opened):
    app = opened()
    panel = app.panels["Zones"]
    app.shell.tabs.setCurrentWidget(panel.widget)
    panel.grid.set_cell(0, 2, "20")
    app.found.zone_native.fail = RuntimeError("native write failed")
    app.shell.apply_button.click()
    failed = app.shell.status.text()
    assert panel.locked and "native write failed" in failed
    app.shell.tabs.setCurrentIndex(0)
    app.shell.tabs.setCurrentWidget(panel.widget)
    assert app.shell.status.text() == failed
    app.shell.tabs.setCurrentIndex(0)
    app.tool.reload()
    app.shell.tabs.setCurrentWidget(panel.widget)
    assert "Zones may be partly written" in app.shell.status.text()
    assert panel.status.text() == ""


def test_metrics_table_when_corrected_or_reverted_then_bar_drops_the_old_text(opened):
    app = opened()
    panel = app.panels["Metrics table"]
    status = app.shell.status
    app.shell.tabs.setCurrentWidget(panel.widget)
    old = panel.grid.cell(0, 1)
    new = str(int(old) - 1)
    revert_ = panel.tab_buttons[-1]
    assert revert_.text() == "Revert" and revert_.isHidden()
    panel.grid.set_cell(0, 1, "abc")
    assert "enter numbers only" in status.text() and not revert_.isHidden()
    panel.grid.set_cell(0, 1, old)
    assert status.text() == panel.subtitle.text() and revert_.isHidden()
    panel.grid.set_cell(0, 1, new)
    assert status.text() == "1 metric field to change" and not revert_.isHidden()
    panel.grid.set_cell(0, 1, "abc")
    panel.grid.set_cell(0, 1, new)
    assert status.text() == "1 metric field to change"
    revert_.click()
    assert status.text() == panel.subtitle.text() and revert_.isHidden()
