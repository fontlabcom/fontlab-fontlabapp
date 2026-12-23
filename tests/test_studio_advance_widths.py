# this_file: tests/test_studio_advance_widths.py
"""Advance Widths (A11): parity with the 7 Scriptmix scripts, dry runs and the one labelled Undo step.

Each write test checks the single ``AppShell.history`` call (label and the
(glyph, master) layers); read-only tabs are checked to leave history and the
layers untouched. Planners are compared with the Scriptmix originals by AST.
"""

from _demo_support import stub_natives

import ast
import importlib
import sys
from types import SimpleNamespace

import pytest
from _studio_qt import studio_qt  # noqa: F401 - fixture
from _widths_anchors_originals import ORIGINALS
from PySide6.QtTest import QSignalSpy, QTest


def _forget_studio_children():
    """Drop loaded studio children and their package attributes (``from .. import x`` reuses those)."""
    import fontlabapp.studios as studios

    for name in [n for n in sys.modules if n.startswith("fontlabapp.studios.")]:
        sys.modules.pop(name)
        studios.__dict__.pop(name.split(".")[2], None)


@pytest.fixture(autouse=True)
def fresh_studios():
    _forget_studio_children()
    yield
    _forget_studio_children()


class Box:
    def __init__(self, left, right):
        self.left, self.right = left, right

    def x(self):
        return self.left

    def width(self):
        return self.right - self.left

    def height(self):
        return 0 if self.right == self.left else 700


class Layer:
    def __init__(self, log, glyph, master, left, right, width, *, auto=False, link=""):
        d = object.__setattr__
        d(self, "log", log)
        d(self, "glyph", glyph)
        d(self, "master", master)
        d(self, "left", left)
        d(self, "right", right)
        d(self, "advanceWidth", width)
        d(self, "autoLayer", auto)
        d(self, "isLocked", False)
        d(self, "isNull", False)
        d(self, "metricsLeft", link)
        d(self, "metricsRight", "")
        d(self, "metricsWidth", "")
        d(self, "shapes", [])
        d(self, "anchors", [])

    @property
    def boundingBox(self):  # noqa: N802 - native API
        return Box(self.left, self.right)

    def applyTransform(self, transform):  # noqa: N802 - native API
        dx = transform.dx()
        self.log.append(("shift", self.glyph, self.master, dx))
        object.__setattr__(self, "left", self.left + dx)
        object.__setattr__(self, "right", self.right + dx)

    def changed(self):
        pass

    def update(self):
        return True

    def __setattr__(self, name, value):
        self.log.append(("set", self.glyph, self.master, name, value))
        object.__setattr__(self, name, value)


class Glyph:
    def __init__(self, name, layers):
        self.name, self.isNull = (
            name,
            False,
        )  # flGlyph has no Unicode binding: it lives on fgPackage
        self._layers = {layer.master: layer for layer in layers}

    @property
    def layers(self):
        return list(self._layers.values())

    def findLayer(self, master):  # noqa: N802 - native API
        return self._layers.get(master)


class Package:
    def __init__(self, masters=("Regular", "Bold"), current="Regular"):
        self.log, self.masters, self.master, self.glyphs, self.id = (
            [],
            list(masters),
            current,
            {},
            7,
        )
        self.axes = []
        self.fg, self.no_fontgate = {}, set()

    @property
    def fgPackage(self):  # noqa: N802 - native API
        return self

    def __getitem__(self, name):
        return self.fg.get(name)

    def add(self, name, metrics, unicodes=(), **kwargs):
        """``metrics``: master -> (left ink edge, right ink edge, advance)."""
        layers = [Layer(self.log, name, m, *v, **kwargs) for m, v in metrics.items()]
        self.glyphs[name] = Glyph(name, layers)
        if name not in self.no_fontgate:
            self.fg[name] = SimpleNamespace(unicodes=list(unicodes))
        return self.glyphs[name]

    def findName(self, name):  # noqa: N802 - native API
        return self.glyphs.get(name)


def package():
    pkg = Package()
    pkg.add("H", {"Regular": (50, 550, 603), "Bold": (60, 640, 707)})
    pkg.add("O", {"Regular": (40, 560, 600), "Bold": (45, 655, 698)})
    pkg.add("zero", {"Regular": (30, 470, 500), "Bold": (30, 500, 560)}, (0x30,))
    pkg.add("one", {"Regular": (100, 400, 480), "Bold": (100, 420, 540)}, (0x31,))
    pkg.add("acutecomb", {"Regular": (-120, -20, 0), "Bold": (-130, -20, 0)}, (0x301,))
    pkg.add("gravecmb", {"Regular": (20, 120, 140), "Bold": (20, 130, 150)}, (0x300,))
    pkg.add("dieresis", {"Regular": (20, 180, 200), "Bold": (20, 190, 210)}, (0xA8,))
    pkg.add("V", {"Regular": (5, 595, 600), "Bold": (5, 555, 560)})
    return pkg


class Recorder:
    """``AppShell.history`` stand-in: records one call, runs mutate and read-back."""

    def __init__(self, shell, mismatches=None, refuse=None):
        self.shell, self.calls, self.mismatches, self.refuse = (
            shell,
            [],
            mismatches,
            refuse,
        )

    def __call__(
        self, label, glyphs, mutate, *, layers, read_back=None, allow_bases=False
    ):
        self.calls.append((label, [g.name for g in glyphs], [(layer.glyph, layer.master) for layer in layers],
                           allow_bases))  # fmt: skip
        if self.refuse:
            self.shell.set_status(self.refuse)
            return None
        mutate()
        found = read_back() if read_back else []
        self.shell.set_status(f"{label}. ")
        return SimpleNamespace(
            mismatches=self.mismatches if self.mismatches is not None else found,
            pending_note="",
        )


def writes(pkg):
    return [
        e
        for e in pkg.log
        if e[0] == "shift" or (e[0] == "set" and e[3] == "advanceWidth")
    ]


@pytest.fixture
def opened(studio_qt, monkeypatch):  # noqa: F811
    from PySide6.QtWidgets import QWidget

    import fontlabapp.core.history.glyphs as history

    class QtPreview(QWidget):
        def __init__(self):
            super().__init__()
            self.calls = []

        def __getattr__(self, name):
            if name.startswith("_"):
                raise AttributeError(name)
            return lambda *args: self.calls.append((name, *args))

    facts = SimpleNamespace(value=history.auto_facts([]))
    monkeypatch.setattr(history, "scan_auto_facts", lambda package: facts.value)

    def open_app(pkg=None, selection=("H", "O")):
        studio = importlib.import_module("fontlabapp.studios.advance_widths")
        pkg = package() if pkg is None else pkg
        chosen = list(selection)
        _kerning = importlib.import_module(
            "fontlabapp.studios._kerning"
        )  # not the package attribute: may be stale
        monkeypatch.setattr(_kerning, "names_selected_names", lambda: list(chosen))
        preview = QtPreview()
        shell = studio.show(
            package=lambda: pkg,
            font=lambda: "font",
            preview=lambda shell, tool: preview,
        )
        studio_qt.owned.append(shell)
        tool = shell.kerning_tool
        recorder = Recorder(shell)
        shell.history = recorder
        panels = {
            title: view.__self__
            for title, view in zip(studio.TAB_TITLES, tool.views, strict=True)
        }
        return SimpleNamespace(shell=shell, tool=tool, pkg=pkg, preview=preview, panels=panels, studio=studio,
                               history=recorder, selection=chosen, facts=facts)  # fmt: skip

    return open_app


def rows(panel, mode=None):
    grid = panel.grids[mode or panel.mode()]
    return [(r.glyph_name, r.layer, tuple(r.values)) for r in grid.rows]


def reselect(app, *names):
    app.selection[:] = names
    app.tool.reload()


# Registry, window, parity ---------------------------------------------------------
def test_show_when_opened_then_five_tabs_preview_and_current_master(opened):
    app = opened()
    assert [
        app.shell.tabs.tabText(i).replace("&&", "&")
        for i in range(app.shell.tabs.count())
    ] == [
        "Table",
        "Round & scale",
        "Tabular",
        "Marks",
        "Chart",
    ]
    assert app.shell.about.text()
    assert (
        app.shell.preview is app.preview
        and ("set_layer", "Regular") in app.preview.calls
    )
    assert app.tool.app == "Advance Widths" and app.tool.masters == ["Regular", "Bold"]


def test_registry_when_imported_then_lazy_and_shared_tool():
    from fontlabapp import studios
    import fontlabapp.studios.advance_widths as aw

    assert aw.register_tabs() == aw.TAB_TITLES == aw.register_tabs()
    assert [s.title for s in studios.tabs(aw.APP)] == list(aw.TAB_TITLES)
    shell = SimpleNamespace()
    assert aw.tool_for(shell) is aw.tool_for(shell) and aw.tool_for(shell).app == aw.APP
    assert not any(
        n.endswith(("rounding", "marks", "chart"))
        for n in sys.modules
        if n.startswith("fontlabapp.studios.")
    )


def _functions(source, names):
    tree = ast.parse(source)
    return [
        ast.dump(n)
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name in names
    ]


@pytest.mark.parametrize(
    "title", ["Round Advances", "Scale Advances", "Tabular Width", "Zero-Width Marks"]
)
def test_planners_when_compared_then_ast_equal_to_scriptmix(title):
    import inspect

    from fontlabapp.studios.advance_widths import widths

    path, digest, names, source = ORIGINALS[title]
    assert len(digest) == 64 and path.startswith("Scripts/")
    ported = "\n\n".join(inspect.getsource(getattr(widths, n)) for n in names)
    assert _functions(ported, names) == _functions(source, names)


def test_constants_when_compared_then_scriptmix_options_and_defaults():
    from fontlabapp.studios.advance_widths import widths as w

    assert w.STEP_DEFAULT == 10 and (w.STEP_MIN, w.STEP_MAX) == (1, 100)
    assert w.DIRECTIONS == [("Nearest", "nearest"), ("Up", "up"), ("Down", "down")]
    assert (
        w.SOURCES == ["Selected glyphs", "All glyphs in the font"]
        and w.PERCENT_DEFAULT == 100.0
    )
    assert [t for t, _ in w.SETS] == [
        "Figures (zero to nine)",
        "Figures and currency signs",
        "Selected glyphs",
    ]
    assert w.WIDTH_MODES == [
        ("Widest in set, per master", "widest"),
        ("Fixed width", "fixed"),
    ]
    assert w.FIXED_DEFAULT == 500 and [k for _, k in w.PLACEMENTS] == [
        "keep",
        "hang",
        "centre",
    ]


# Round (Scriptmix TODO:76) ------------------------------------------------------
def test_rounded_when_step_one_then_whole_units_and_steps_two_to_hundred_unchanged():
    from fontlabapp.studios.advance_widths import widths

    assert [widths.rounded(603.5, 1, d) for d in ("nearest", "up", "down")] == [
        604,
        604,
        603,
    ]
    assert (
        widths.rounded(603.2, 1, "up") == 604
        and widths.rounded(603.0, 1, "down") == 603
    )
    for step in (2, 10, 37, 100):
        for width in (0, 1, 603, 707.5, 1050):
            assert widths.rounded(width, step, "nearest") % step == 0
            assert abs(widths.rounded(width, step, "nearest") - width) <= step / 2
    assert (
        widths.rounded(603, 2, "nearest") == 604
        and widths.rounded(605, 10, "nearest") == 610
    )
    assert (
        widths.rounded(649, 100, "down") == 600
        and widths.rounded(601, 100, "up") == 700
    )


def test_round_tab_when_step_spin_then_range_one_to_hundred_default_ten(opened):
    p = opened().panels["Round & scale"]
    assert (p.step.minimum(), p.step.maximum(), p.step.value()) == (1, 100, 10)
    assert p.percent.isEnabled() is False and p.step.isEnabled()


def test_round_when_step_one_then_dry_run_and_one_labelled_undo(opened):
    app = opened()
    p = app.panels["Round & scale"]
    p.scope.setCurrentIndex(1)
    p.step.setValue(1)
    assert QSignalSpy(p._timer.timeout).wait(1000)
    assert (
        rows(p) == [] and p.count.text() == "Nothing to change"
    )  # whole units already
    object.__setattr__(app.pkg.glyphs["H"].findLayer("Regular"), "advanceWidth", 603.4)
    app.tool.reload()
    assert rows(p) == [("H", "Regular", ("Regular", "603.4", "603", "-0.4", ""))]
    assert p.count.text() == "1 layer will change" and p.apply_button.isEnabled()
    assert app.history.calls == []
    assert p.apply()
    assert app.history.calls == [
        ("Advance Widths: round advances H", ["H"], [("H", "Regular")], False)
    ]
    assert app.tool.status == "Rounded advances on 1 layer in 1 glyph."
    assert writes(app.pkg) == [("set", "H", "Regular", "advanceWidth", 603)]


def test_round_when_step_two_to_hundred_then_unchanged_behaviour(opened):
    app = opened()
    p = app.panels["Round & scale"]
    p.scope.setCurrentIndex(1)
    p.step.setValue(2)
    assert QSignalSpy(p._timer.timeout).wait(1000)
    assert [r[:2] for r in rows(p)] == [("H", "Regular"), ("H", "Bold")]
    p.step.setValue(100)
    assert QSignalSpy(p._timer.timeout).wait(1000)
    assert rows(p) == [("H", "Regular", ("Regular", "603", "600", "-3", "")), ("H", "Bold", ("Bold", "707", "700", "-7", "")),
                       ("O", "Bold", ("Bold", "698", "700", "+2", ""))]  # fmt: skip
    assert (
        p.subtitle.text()
        == "Rounds 4 layers to multiples of 100. Outlines and left sidebearings stay put. (H, O)"
    )
    p.direction.setCurrentIndex(1)  # Up
    assert [r[2][2] for r in rows(p)] == [
        "700",
        "800",
        "700",
    ]  # O Regular is already 600
    assert p.apply()
    label, names, layers, _ = app.history.calls[0]
    assert label == "Advance Widths: round advances 2 glyphs" and names == ["H", "O"]
    assert layers == [("H", "Regular"), ("H", "Bold"), ("O", "Bold")]
    assert len(app.history.calls) == 1 and not [
        e for e in app.pkg.log if e[0] == "shift"
    ]


def test_round_when_all_glyphs_source_then_font_glyph_list(opened, monkeypatch):
    from fontlabapp.core import scripting

    app = opened(selection=())
    monkeypatch.setattr(
        scripting,
        "names_font_glyphs",
        lambda: [("V", [86]), ("missing", []), ("H", [72])],
    )
    p = app.panels["Round & scale"]
    assert p.subtitle.text() == "Select glyphs in the Font window, then press Refresh."
    p.source.setCurrentIndex(1)
    assert [r[0] for r in rows(p)] == ["H"]  # V is already a multiple of 10 in Regular


# Scale ------------------------------------------------------------------------------
def test_scale_when_percent_then_split_shift_and_one_undo(opened):
    app = opened(selection=("V",))
    p = app.panels["Round & scale"]
    p.action.setCurrentIndex(1)
    assert (
        p.percent.minimum(),
        p.percent.maximum(),
        p.percent.value(),
        p.percent.suffix(),
    ) == (10.0, 400.0, 100.0, " %")
    assert (
        rows(p) == []
        and p.count.text() == "Nothing to change"
        and not p.apply_button.isEnabled()
    )
    p.percent.setValue(110.0)
    assert QSignalSpy(p._timer.timeout).wait(1000)
    assert rows(p, "scale") == [("V", "Regular", ("Regular", "600", "660", "+30", ""))]
    assert (
        p.subtitle.text()
        == "Scales the advance of 1 glyph to 110 %. The change is split between both sidebearings. (V)"
    )
    assert p.apply()
    assert app.history.calls[0][:3] == (
        "Advance Widths: scale advances V",
        ["V"],
        [("V", "Regular")],
    )
    assert writes(app.pkg) == [
        ("shift", "V", "Regular", 30),
        ("set", "V", "Regular", "advanceWidth", 660),
    ]


# Dry run: stale refusal, partly applied, refusal, auto bases ---------------------------
def test_apply_when_layer_changed_after_dry_run_then_refused_press_refresh(opened):
    app = opened()
    p = app.panels["Round & scale"]
    assert p.work
    object.__setattr__(app.pkg.glyphs["H"].findLayer("Regular"), "advanceWidth", 611)
    assert not p.apply()
    assert app.history.calls == [] and writes(app.pkg) == []
    assert (
        app.tool.status
        == "Advance Widths: Advance widths changed since the dry run; press Refresh."
    )


def test_apply_when_component_locked_after_dry_run_then_refused_press_refresh(opened, monkeypatch):
    """The lock is no metric, so the fingerprint of the layer cannot show it."""
    from fontlabapp.core import scripting

    app = opened(selection=("V",))
    p = app.panels["Round & scale"]
    p.action.setCurrentIndex(1)
    p.percent.setValue(110.0)
    assert QSignalSpy(p._timer.timeout).wait(1000) and p.work
    monkeypatch.setattr(scripting, "_shift_note", lambda glyph, layer: "locked component, kept")
    assert not p.apply()
    assert app.history.calls == [] and writes(app.pkg) == []
    assert app.tool.status.endswith("press Refresh.")


def test_spin_when_stepping_then_locked_components_are_asked_once_until_refresh(opened, monkeypatch):
    from fontlabapp.core import scripting

    app = opened(selection=("V",))
    p = app.panels["Round & scale"]
    p.action.setCurrentIndex(1)
    asked = []
    monkeypatch.setattr(scripting, "_shift_note", lambda glyph, layer: asked.append(glyph.name) or "")
    for percent in (110.0, 120.0, 130.0):
        p.percent.setValue(percent)
        assert QSignalSpy(p._timer.timeout).wait(1000) and p.work
    assert asked == ["V"]
    app.tool.reload()
    assert asked == ["V", "V"]


@pytest.mark.parametrize("native_ids", [False, True])
def test_apply_when_equal_metrics_replace_layer_then_refuse_before_history(
    opened, native_ids
):
    pkg = package()
    old = pkg.findName("H").findLayer("Regular")
    if native_ids:
        old.id = 10
    app = opened(pkg)
    panel = app.panels["Round & scale"]
    new = pkg.add("H", {"Regular": (50, 550, 603), "Bold": (60, 640, 707)}).findLayer(
        "Regular"
    )
    if native_ids:
        new.id = 11
    assert not panel.apply()
    assert "changed since the dry run" in app.tool.status
    assert app.history.calls == [] and writes(pkg) == []
    assert new.advanceWidth == old.advanceWidth == 603


@pytest.mark.parametrize("field", ["metricsLeft", "metricsRight", "metricsWidth"])
def test_apply_when_link_added_after_preview_then_refuse_before_history(opened, field):
    app = opened(selection=("H",))
    panel = app.panels["Round & scale"]
    assert panel.work
    setattr(app.pkg.findName("H").findLayer("Regular"), field, "=O")
    assert not panel.apply()
    assert "changed since the dry run" in app.tool.status
    assert not app.history.calls and not writes(app.pkg)
    app.tool.reload()
    assert not panel.work and "metrics link" in rows(panel)[0][2][-1]


def test_apply_when_glyph_removed_after_dry_run_then_refused(opened):
    app = opened()
    p = app.panels["Round & scale"]
    del app.pkg.glyphs["O"]
    p.work = p.work + [w for w in p.entries if w.glyph.name == "O"][:1]
    assert not p.apply() and app.history.calls == []


def test_apply_when_read_back_mismatch_then_partly_applied_with_rounding_note(opened):
    app = opened()
    app.history.mismatches = ["H · Regular: advance 603.2, planned 600"]
    p = app.panels["Round & scale"]
    assert p.apply()
    assert app.tool.status == (
        "Partly applied: "
        "H · Regular: advance 603.2, planned 600. Check Preferences > Rounding."
    )


def test_apply_when_shell_refuses_then_status_kept_and_false(opened):
    app = opened()
    app.history.refuse = "Refused: H is open in a Glyph window."
    assert not app.panels["Round & scale"].apply()
    assert (
        app.tool.status == "Refused: H is open in a Glyph window."
        and writes(app.pkg) == []
    )


def test_auto_bases_when_rebuild_note_then_refused_until_tick_and_reset_for_other_glyphs(
    opened,
):
    import fontlabapp.core.history.glyphs as history

    app = opened()
    app.facts.value = history.auto_facts([("Hbar", True, ("H",)), ("H", False, ())])
    app.tool.reload()
    p = app.panels["Round & scale"]
    assert not p.allow.isChecked() and p.allow.isVisibleTo(p.widget)
    assert p.count.text().startswith("Refused. FontLab rebuilds auto glyphs Hbar")
    assert (
        p.count.text().endswith('Tick "Edit bases of auto glyphs anyway" to go on.')
        and not p.apply_button.isEnabled()
    )
    p.allow.setChecked(True)
    assert p.apply_button.isEnabled() and "1 layer will change" in p.count.text()
    assert p.apply() and app.history.calls[0][3] is True
    reselect(app, "H", "V")
    p.step.setValue(7)
    assert QSignalSpy(p._timer.timeout).wait(1000)
    assert not p.allow.isChecked()  # another glyph set: the tick resets


def test_apply_when_nothing_planned_then_refused_without_history(opened):
    app = opened(selection=())
    p = app.panels["Round & scale"]
    assert not p.apply_button.isEnabled() and not p.apply() and app.history.calls == []
    assert app.tool.status == "Advance Widths: Nothing to change."


def test_survey_when_auto_or_linked_layer_then_listed_as_skipped(opened):
    pkg = package()
    pkg.add("Hlink", {"Regular": (50, 550, 603)}, link="=H")
    pkg.add("Hauto", {"Regular": (50, 550, 603)}, auto=True)
    app = opened(pkg, selection=("Hlink", "Hauto"))
    p = app.panels["Round & scale"]
    assert rows(p) == [("Hlink", "Regular", ("Regular", "", "", "", "metrics link or expression (skipped)")),
                       ("Hauto", "Regular", ("Regular", "", "", "", "auto layer (skipped)"))]  # fmt: skip
    assert p.count.text() == "Nothing to change" and not p.apply_button.isEnabled()


# Tabular ----------------------------------------------------------------------------
def test_tabular_when_widest_then_shared_width_centred_and_one_undo(opened):
    app = opened(selection=())
    p = app.panels["Tabular"]
    assert (
        p.fixed.minimum(),
        p.fixed.maximum(),
        p.fixed.value(),
        p.fixed.isEnabled(),
    ) == (1, 5000, 500, False)
    assert rows(p) == [("one", "Regular", ("Regular", "480", "500", "100", "100", ""))]
    assert (
        p.subtitle.text()
        == "2 glyphs get one shared width and centred outlines. (zero, one)"
    )  # all planned, as the original
    assert p.apply()
    assert app.history.calls[0][:3] == (
        "Advance Widths: set tabular width one",
        ["one"],
        [("one", "Regular")],
    )
    assert writes(app.pkg) == [("set", "one", "Regular", "advanceWidth", 500)]


def test_tabular_when_fixed_or_selected_or_empty_then_original_rules(opened):
    pkg = Package()
    pkg.add("H", {"Regular": (50, 550, 603), "Bold": (50, 550, 603)})
    app = opened(pkg, selection=("H",))
    p = app.panels["Tabular"]
    assert (
        p.subtitle.text()
        == "The font has none of these glyphs. Select your figures and use Selected glyphs."
    )
    p.group.setCurrentIndex(2)
    p.width_mode.setCurrentIndex(1)
    assert p.fixed.isEnabled()
    p.fixed.setValue(700)
    assert QSignalSpy(p._timer.timeout).wait(1000)
    assert rows(p) == [("H", "Regular", ("Regular", "603", "700", "50", "100", ""))]


def test_check_tabular_when_run_then_read_only_report_and_no_history(
    opened, monkeypatch
):
    from fontlabapp.studios.advance_widths import widths

    app = opened()
    tm = widths._backends.tabular
    report = tm.compare((("zero", 500.0), ("one", 480.0)), "12:00:00")
    monkeypatch.setattr(tm, "capture", lambda: report)
    p = app.panels["Tabular"]
    p.check_button.click()
    assert [(r.glyph_name, r.layer, tuple(r.values)) for r in p.checked.rows] == [
        ("zero", None, ("500.0", "✅ same")),
        ("one", None, ("480.0", "❌ different")),
    ]
    before = list(app.preview.calls)
    p.checked.row_selected.emit("zero", None)
    assert app.preview.calls == before, (
        "Occurrence-only report must not invent a master for activation"
    )
    assert p.summary.text() == (
        "Tabular width checker @ 12:00:00: 1 glyphs are on same width. "
        "1 glyphs are on different width."
    )
    monkeypatch.setattr(
        tm,
        "capture",
        lambda: (_ for _ in ()).throw(
            ValueError("Select glyph layers before checking tabular widths.")
        ),
    )
    p.check_button.click()
    assert (
        p.summary.text() == "Select glyph layers before checking tabular widths."
        and p.checked.rows == []
    )
    assert app.history.calls == [] and writes(app.pkg) == []


# Marks -----------------------------------------------------------------------------
def test_marks_when_filter_and_placement_then_original_plans(opened):
    app = opened(selection=("acutecomb", "gravecmb", "dieresis"))
    p = app.panels["Marks"]
    assert (
        p.only_marks.isChecked()
        and p.only_marks.text()
        == "Only combining marks (Mn, Me, or name ending in comb)"
    )
    assert rows(p) == [("gravecmb", "Regular", ("Regular", "140", "0", "+0", ""))]
    p.placement.setCurrentIndex(1)
    assert rows(p) == [("gravecmb", "Regular", ("Regular", "140", "0", "-140", ""))]
    p.placement.setCurrentIndex(2)
    assert rows(p) == [("acutecomb", "Regular", ("Regular", "0", "0", "+70", "")),
                       ("gravecmb", "Regular", ("Regular", "140", "0", "-70", ""))]  # fmt: skip
    p.only_marks.setChecked(False)
    assert "dieresis" in [r[0] for r in rows(p)]
    assert p.apply()
    assert app.history.calls[0][0] == "Advance Widths: zero mark widths 3 glyphs"


def test_marks_when_glyph_has_no_fontgate_entry_then_named_refusal(opened):
    pkg = package()
    pkg.add("ghost", {"Regular": (10, 90, 100)})
    del pkg.fg["ghost"]
    p = opened(pkg=pkg, selection=("ghost",)).panels["Marks"]
    assert "ghost" in p.subtitle.text() and "no FontGate glyph" in p.subtitle.text()


def test_marks_when_unicodes_live_on_fontgate_then_mark_found_without_glyph_attribute(
    opened,
):
    app = opened(selection=("gravecmb",))
    assert not hasattr(app.pkg.glyphs["gravecmb"], "unicodes")
    assert [r[0] for r in rows(app.panels["Marks"])] == ["gravecmb"]


def test_marks_when_no_mark_selected_then_original_message(opened):
    p = opened(selection=("H",)).panels["Marks"]
    assert (
        p.subtitle.text()
        == "The selection has no combining marks. Select marks, or clear the filter."
    )


# Read-only tabs ------------------------------------------------------------------
def test_table_when_refreshed_then_masters_columns_progression_and_no_writes(opened):
    pkg = package()
    pkg.masters.append("Black")
    app = opened(pkg, selection=("H", "V"))
    p = app.panels["Table"]
    assert list(p.grid.columns) == ["Glyph", "Regular", "Bold", "Black", "Progression"]
    assert [(r.glyph_name, r.layer, tuple(r.values)) for r in p.grid.rows] == [
        ("H", "Regular", (603, 707, "–", "rising")),
        ("V", "Regular", (600, 560, "–", "falling")),
    ]
    assert (
        p.subtitle.text()
        == "2 glyphs × 3 masters, masters in font order: Regular → Bold → Black"
    )
    assert (
        p.status.text() == "0 of 2 glyphs with a mixed progression"
        and not p.select_button.isEnabled()
    )
    pkg.masters.remove("Black")
    app.tool.reload()
    assert list(p.grid.columns) == ["Glyph", "Regular", "Bold", "Progression"]
    assert app.history.calls == [] and pkg.log == []


def test_table_when_mixed_then_flag_filter_and_select(opened):
    pkg = package()
    pkg.masters.append("Black")
    pkg.add("W", {"Regular": (0, 0, 600), "Bold": (0, 0, 700), "Black": (0, 0, 650)})
    app = opened(pkg, selection=("H", "W"))
    p = app.panels["Table"]
    assert p.status.text() == "1 of 2 glyphs with a mixed progression"
    p.only_flagged.setChecked(True)
    assert [(r.glyph_name, tuple(r.values)) for r in p.grid.rows] == [
        ("W", (600, 700, 650, "⚠ mixed"))
    ]
    selected = []
    app.tool.select = lambda names: selected.append(list(names)) or len(selected[-1])
    p.select_button.click()
    assert (
        selected == [["W"]] and p.status.text() == "Selected 1 glyph in the Font window"
    )
    p.grid.row_selected.emit("W", "Regular")
    assert ("set_text", "/W") in app.preview.calls
    assert app.history.calls == [] and pkg.log == []


def test_table_when_selected_glyph_vanished_then_original_refusal_not_dropped(opened):
    app = opened(selection=("H", "missing", "V"))
    p = app.panels["Table"]
    assert (
        p.subtitle.text()
        == "Advance Widths: Selected glyph source changed; reopen this tool."
    )
    assert p.rows == [] and p.grid.rows == [] and not p.select_button.isEnabled()
    assert app.history.calls == []


def _mixed_table(opened):
    pkg = package()
    pkg.masters.append("Black")
    pkg.add("W", {"Regular": (0, 0, 600), "Bold": (0, 0, 700), "Black": (0, 0, 650)})
    app = opened(pkg, selection=("H", "W"))
    selected = []
    app.tool.select = lambda names: selected.append(list(names)) or len(selected[-1])
    return pkg, app, app.panels["Table"], selected


@pytest.mark.parametrize(("change", "message"), [
    (lambda pkg: object.__setattr__(pkg.glyphs["W"].findLayer("Black"), "advanceWidth", 720),
     "Source changed since preview; refresh this tool."),
    (lambda pkg: object.__setattr__(pkg.glyphs["W"].findLayer("Black"), "advanceWidth", 650.4),
     "Source changed since preview; refresh this tool."),
    (lambda pkg: pkg.masters.remove("Black"), "Masters changed since preview; refresh this tool."),
    (lambda pkg: setattr(pkg, "master", "Bold"), "Masters changed since preview; refresh this tool."),
    (lambda pkg: pkg.glyphs.pop("W"), "Selected glyph source changed; reopen this tool."),
])  # fmt: skip
def test_table_when_source_changed_before_select_flagged_then_preflight_refuses_and_clears(
    opened, change, message
):
    pkg, app, p, selected = _mixed_table(opened)
    assert p.select_button.isEnabled()
    change(pkg)
    p.select_button.click()
    assert selected == [] and app.tool.status == f"Advance Widths: {message}"
    assert p.rows == [] and p.grid.rows == [] and not p.select_button.isEnabled()
    assert app.history.calls == []


def test_table_when_not_refreshed_then_select_flagged_preflight_refuses(opened):
    _, app, p, selected = _mixed_table(opened)
    p.source = None
    p.run(p.select_flagged)
    assert (
        selected == []
        and app.tool.status
        == "Advance Widths: Results are incomplete; refresh or reopen this tool."
    )


def test_table_when_unchanged_then_select_flagged_preflight_passes(opened):
    _, app, p, selected = _mixed_table(opened)
    p.select_button.click()
    p.select_button.click()
    assert (
        selected == [["W"], ["W"]]
        and p.status.text() == "Selected 1 glyph in the Font window"
    )


def test_chart_when_refreshed_then_series_capped_and_no_writes(opened):
    pkg = package()
    for i in range(13):
        pkg.add(f"g{i}", {"Regular": (0, 10, 100 + i), "Bold": (0, 10, 200 + i)})
    app = opened(pkg, selection=[f"g{i}" for i in range(13)])
    p = app.panels["Chart"]
    assert p.chart.masters == ["Regular", "Bold"] and len(p.chart.series) == 12
    assert p.chart.series[0] == ("g0", [100.0, 200.0])
    assert p.status.text() == "Advance widths across 2 masters · first 12 glyphs shown"
    reselect(app, "H")
    assert (
        p.status.text() == "Advance widths across 2 masters"
        and p.subtitle.text() == "1 glyph"
    )
    reselect(app)
    assert (
        p.chart.series == []
        and p.subtitle.text() == "Select glyphs in the Font window, then press Refresh."
    )
    assert app.history.calls == [] and pkg.log == []


# Containment and no font --------------------------------------------------------
FAILURE = "The original font is no longer current; reopen this tool."


def test_refresh_when_one_tab_read_fails_then_contained_and_other_tabs_refreshed(
    opened, monkeypatch
):
    from fontlabapp.studios.advance_widths import widths

    app = opened()
    monkeypatch.setattr(
        widths, "width_report", lambda *a: (_ for _ in ()).throw(RuntimeError(FAILURE))
    )
    app.tool.reload()
    p = app.panels
    assert (
        p["Table"].subtitle.text() == f"Advance Widths: {FAILURE}"
        and p["Table"].rows == []
    )
    assert (
        p["Round & scale"].work and p["Chart"].chart.series
    )  # later tabs still refreshed
    monkeypatch.setattr(
        widths, "survey", lambda *a: (_ for _ in ()).throw(KeyError("x"))
    )
    app.tool.reload()
    assert (
        p["Round & scale"].work == []
        and not p["Round & scale"].apply_button.isEnabled()
    )
    assert (
        p["Tabular"].subtitle.text() == "Advance Widths: 'x'"
        and p["Chart"].chart.series
    )


def test_show_when_no_font_then_every_tab_says_open_a_font(studio_qt):  # noqa: F811
    import fontlabapp.studios.advance_widths as aw

    shell = aw.show(package=lambda: None, font=lambda: None)
    studio_qt.owned.append(shell)
    tool = shell.kerning_tool
    assert tool.preview is None and tool.package is None
    for view in tool.views:
        assert view.__self__.subtitle.text() == "Open a font first."
    assert not tool.views[1].__self__.apply_button.isEnabled()


def test_facade_when_called_then_backend_namespaces():
    from fontlabapp.core import scripting

    a, b = scripting.advance_widths_backends(), scripting.anchor_transfer_backends()
    assert a.panel.__name__ == "fontlabapp.metrics.panel.model" and a.tabular.capture
    assert a.inspectors.report and a.masters.master_order and a.history.scan_auto_facts
    assert (
        b.writer.prepare
        and b.copy.plan
        and b.crossfont.native.Backend
        and b.crossfont.capture.read
    )
    assert b.crossfont.transaction.publish and b.catalog and b.history.auto_facts


def test_demo_when_run_then_opens_or_reports_error(monkeypatch):
    import runpy
    from pathlib import Path

    import fontlabapp.qt.dialogs as dialogs
    import fontlabapp.studios.advance_widths as aw

    path = (
        Path(__file__).resolve().parents[1]
        / "examples/demos"
        / "Metrics"
        / "Advance Widths Demo.py"
    )
    opened_with = []
    monkeypatch.setattr(aw, "show", lambda: opened_with.append(True))
    runpy.run_path(str(path), run_name="__main__")
    assert opened_with == [True]
    runpy.run_path(str(path), run_name="imported")
    assert opened_with == [True]
    said = []
    monkeypatch.setattr(
        aw, "show", lambda: (_ for _ in ()).throw(RuntimeError("no font"))
    )
    monkeypatch.setattr(
        dialogs, "run_standard_message_box", lambda *a: said.append(a[3])
    )
    import fontlabapp

    qt = SimpleNamespace(QtGui=SimpleNamespace(QMessageBox=SimpleNamespace(Ok=1)))
    stub_natives(
        monkeypatch,
        fontlabapp,
        lambda name: (
            qt if name == "PythonQt" else SimpleNamespace(MainWindow=lambda: None)
        ),
    )
    runpy.run_path(str(path), run_name="__main__")
    assert said == ["Advance Widths did not open: no font"]


def test_wp03_round_reports_auto_skips_after_successful_write(opened):
    pkg = package()
    pkg.add("automatic", {"Regular": (0, 0, 601), "Bold": (0, 0, 703)}, auto=True)
    app = opened(pkg, selection=("H", "automatic"))
    panel = app.panels["Round & scale"]
    panel.scope.setCurrentIndex(1)
    app.shell.tabs.setCurrentIndex(1)
    app.shell.preview_button.click()
    assert not app.history.calls
    app.shell.apply_button.click()
    assert len(app.history.calls) == 1
    assert "2 layers skipped (auto)" in app.tool.status


def test_wp03_refresh_selection_and_close_buttons_use_actual_shell(opened):
    app = opened(selection=("H",))
    panel = app.panels["Round & scale"]
    app.shell.tabs.setCurrentIndex(1)
    assert {entry.glyph.name for entry in panel.entries} == {"H"}
    app.selection[:] = ["O"]
    app.shell.refresh_button.click()
    assert {entry.glyph.name for entry in panel.entries} == {"O"}
    assert app.shell.widget.isVisible()
    app.shell.close_button.click()
    assert app.shell.closed and app.shell._close_complete
    assert app.shell.connections == []
    assert not app.shell.widget.isVisible()
    assert app.shell._delete_scheduled and app.shell._close_error is None


@pytest.mark.parametrize("during", ["refresh", "selection"])
def test_table_when_master_domain_changes_during_scan_then_refuse_and_clear(
    opened, monkeypatch, during
):
    from fontlabapp.studios.advance_widths import widths

    pkg, app, panel, selected = _mixed_table(opened)
    original = widths.width_report

    def report(*args):
        rows = original(*args)
        pkg.master = "Bold"
        return rows

    monkeypatch.setattr(widths, "width_report", report)
    if during == "refresh":
        panel.reload_view()
    else:
        panel.select_button.click()
    assert not panel.rows and panel.source is None and panel.domain is None
    assert not panel.select_button.isEnabled() and not selected
    assert "changed" in app.tool.status


def test_tabular_selected_empty_scope_reports_selection_requirement(opened):
    app = opened(selection=())
    panel = app.panels["Tabular"]
    panel.group.setCurrentIndex(2)
    assert panel.entries == [] and not panel.apply_button.isEnabled()
    assert "Select glyphs" in panel.subtitle.text()


def test_tabular_refresh_during_control_construction_does_not_read_missing_report(
    monkeypatch, studio_qt
):  # noqa: F811
    module = importlib.import_module("fontlabapp.studios.advance_widths.tabular")
    calls = []
    monkeypatch.setattr(module.LayerPanel, "refresh", lambda panel: calls.append(panel))
    panel = object.__new__(module.TabularPanel)
    panel.refresh()
    assert calls == [panel] and not hasattr(panel, "report")


def test_window_when_opened_then_every_control_has_help_and_selection_is_shown(opened):
    from fontlabapp.qt.help import missing_help

    app = opened()
    assert missing_help(app.shell.widget) == []
    assert ("set_text", "/H/O") in app.shell.preview.calls


def test_round_when_over_400_changes_then_table_lists_every_apply_target(opened):
    pkg = package()
    names = [f"g{i}" for i in range(401)]
    for name in names:
        pkg.add(name, {"Regular": (50, 550, 603)})
    app = opened(pkg, selection=names)
    panel = app.panels["Round & scale"]
    displayed = [r[0] for r in rows(panel)]
    assert displayed == names
    assert panel.apply()
    assert app.history.calls[0][1] == displayed


@pytest.mark.parametrize("title", ["Round & scale", "Tabular", "Marks"])
def test_apply_when_filter_hides_width_targets_then_requires_all_rows(opened, title):
    app = opened(selection=("H", "gravecmb"))
    panel = app.panels[title]
    app.shell.tabs.setCurrentWidget(panel.widget)
    grid = panel.grids[panel.mode()]
    assert app.shell.apply_button.isEnabled()
    grid.filter_box.setText("absent")
    assert grid.proxy.rowCount() == 0
    assert not app.shell.apply_button.isEnabled()
    assert not panel.apply() and app.history.calls == []
    grid.filter_box.clear()
    assert app.shell.apply_button.isEnabled()


def test_refresh_when_table_cannot_display_plan_then_no_apply(opened, monkeypatch):
    app = opened()
    panel = app.panels["Round & scale"]
    grid = panel.grids[panel.mode()]
    set_rows = grid.set_rows

    def fail_on_new_rows(records):
        if records:
            raise RuntimeError("Cannot display preview")
        set_rows(records)

    monkeypatch.setattr(grid, "set_rows", fail_on_new_rows)
    with pytest.raises(RuntimeError, match="Cannot display preview"):
        panel.refresh()
    assert not panel.ready()
    assert not panel.apply() and app.history.calls == []


def test_spin_when_stepping_then_one_refresh_after_pause(opened, monkeypatch):
    app = opened(selection=("H",))
    panel = app.panels["Round & scale"]
    original = panel.planner
    calls = []

    def counted(*args):
        calls.append(panel.step.value())
        return original(*args)

    monkeypatch.setattr(panel, "planner", counted)
    panel.step.setValue(2)
    panel.step.setValue(3)
    panel.step.setValue(4)
    assert calls == []
    QTest.qWait(300)
    assert calls == [4]
    assert rows(panel)[0][2][2] == "604"


@pytest.mark.parametrize("control", ["step", "percent", "fixed"])
def test_apply_when_spin_pending_then_flush_latest_before_write(opened, control):
    app = opened(selection=("H",))
    panel = app.panels["Tabular" if control == "fixed" else "Round & scale"]
    app.shell.tabs.setCurrentWidget(panel.widget)
    if control == "fixed":
        panel.group.setCurrentIndex(2)
        panel.width_mode.setCurrentIndex(1)
    if control == "percent":
        panel.action.setCurrentIndex(1)
    before = rows(panel)
    getattr(panel, control).setValue({"step": 4, "percent": 200, "fixed": 700}[control])
    assert rows(panel) == before
    app.shell.apply_button.click()
    assert len(app.history.calls) == 1
    assert (
        app.pkg.findName("H").findLayer("Regular").advanceWidth
        == {"step": 604, "percent": 1206, "fixed": 700}[control]
    )
    assert not panel._timer.isActive()


def test_apply_when_spin_cancels_all_changes_then_no_previous_plan_written(opened):
    app = opened(selection=("H",))
    panel = app.panels["Round & scale"]
    assert panel.work
    panel.step.setValue(1)
    assert not panel.apply()
    assert rows(panel) == [] and app.history.calls == []


def test_spin_when_window_closes_then_no_delayed_read(opened, monkeypatch):
    app = opened()
    panel = app.panels["Round & scale"]
    reads = []
    monkeypatch.setattr(panel, "refresh", lambda: reads.append(True))
    panel.step.setValue(4)
    app.shell.close()
    QTest.qWait(300)
    assert reads == []


def test_marks_keep_names_until_refresh_and_refuse_missing_even_if_filtered(opened):
    app = opened(selection=("gravecmb", "H"))
    panel = app.panels["Marks"]
    app.selection[:] = ["O"]
    panel.placement.setCurrentIndex(1)
    assert rows(panel) == [("gravecmb", "Regular", ("Regular", "140", "0", "-140", ""))]
    del app.pkg.glyphs["H"]
    assert not panel.apply() and not app.history.calls
    assert "missing" in app.tool.status
    panel.only_marks.setChecked(False)
    assert not rows(panel)
    app.tool.reload()
    assert [r[0] for r in rows(panel)] == ["O"]


@pytest.mark.parametrize(
    "change", ["link", "auto", "encoding", "master", "base", "new"]
)
def test_marks_when_eligibility_changes_then_refuse_before_history(opened, change):
    import fontlabapp.core.history.glyphs as history

    app = opened(selection=("gravecmb", "dieresis"))
    panel = app.panels["Marks"]
    layer = app.pkg.findName("gravecmb").findLayer("Regular")
    if change == "link":
        layer.metricsWidth = "=H"
    elif change == "auto":
        layer.autoLayer = True
    elif change == "encoding":
        app.pkg.fg["gravecmb"].unicodes.clear()
    elif change == "master":
        app.pkg.master = "Bold"
    elif change == "base":
        app.facts.value = history.auto_facts([("auto", True, ("gravecmb",))])
    else:
        app.pkg.fg["dieresis"].unicodes.append(0x301)
    assert not panel.apply() and not app.history.calls and not writes(app.pkg)
    assert "Refresh" in app.tool.status


def test_chart_when_master_changes_during_read_then_clear(opened, monkeypatch):
    from fontlabapp.studios.advance_widths import widths

    app = opened()
    panel = app.panels["Chart"]
    original = widths.master_widths

    def change(glyph, order):
        app.pkg.master = "Bold"
        return original(glyph, order)

    monkeypatch.setattr(widths, "master_widths", change)
    panel.reload_view()
    assert not panel.chart.series and not panel.data
    assert "changed" in panel.subtitle.text()


@pytest.mark.parametrize("failure", ["font", "paint"])
def test_chart_when_draw_fails_then_clear_and_report(opened, monkeypatch, failure):
    app = opened()
    panel = app.panels["Chart"]
    panel.chart.grab()
    assert not panel.chart.paint_error
    if failure == "font":
        app.pkg.isNull = True
    else:

        def fail(painter):
            raise RuntimeError("paint error")

        monkeypatch.setattr(panel.chart, "draw", fail)
    panel.chart.grab()
    assert not panel.chart.series and not panel.data
    assert "Drawing failed" in panel.status.text()
    assert ("closed" if failure == "font" else "paint error") in panel.status.text()


def test_chart_ink_area_when_nested_then_counters_subtracted_and_missing_zero(opened):
    from fontlabapp.qt.help import missing_help
    from PySide6.QtGui import QTransform

    def square(a, b):
        nodes = [
            SimpleNamespace(x=x, y=y, isOn=lambda: True)
            for x, y in ((a, a), (b, a), (b, b), (a, b))
        ]
        return SimpleNamespace(nodes=lambda: nodes)

    pkg = package()
    pkg.axes = [SimpleNamespace(shortName="wght")]
    pkg.location = lambda master: {"wght": 1 if master == "Regular" else 0}
    names = [f"g{i}" for i in range(11)]
    for name in names:
        glyph = pkg.add(name, {"Regular": (0, 100, 100)})
        glyph.findLayer("Regular").shapes.append(
            SimpleNamespace(
                transform=QTransform(),
                contours=[square(0, 100), square(10, 90), square(20, 80)],
            )
        )
    app = opened(pkg, selection=names)
    panel = app.panels["Chart"]
    panel.ink.setChecked(True)
    panel.bars.grab()
    assert not panel.bars.paint_error
    assert panel.bars.masters == ["Bold", "Regular"]
    assert panel.bars.groups == [(n, [0.0, 7200.0]) for n in names[:10]]
    assert panel.table.horizontalHeaderItem(2).text() == "Regular (units²)"
    assert panel.table.item(0, 2).text() == "7,200"
    assert "overlapping" in panel.status.text() and "first 10" in panel.status.text()
    assert missing_help(app.shell.widget) == []
    app.pkg.isNull = True
    panel.bars.grab()
    assert not panel.bars.groups and panel.table.rowCount() == 0
    assert not app.history.calls and not writes(pkg)


def test_marks_when_master_changes_during_survey_then_refuse(opened, monkeypatch):
    from fontlabapp.studios.advance_widths import widths

    app = opened(selection=("gravecmb",))
    survey = widths.survey

    def change(*args):
        app.pkg.master = "Bold"
        return survey(*args)

    monkeypatch.setattr(widths, "survey", change)
    assert not app.panels["Marks"].apply()
    assert not app.history.calls and not writes(app.pkg)


def test_marks_when_dependants_change_beyond_label_then_reset_consent(opened):
    import fontlabapp.core.history.glyphs as history

    app = opened(selection=("gravecmb",))
    facts = [(f"a{i}", True, ("gravecmb",)) for i in range(5)]
    app.facts.value = history.auto_facts([*facts, ("x", True, ("gravecmb",))])
    app.tool.reload()
    panel = app.panels["Marks"]
    panel.allow.setChecked(True)
    assert panel.ready()
    app.facts.value = history.auto_facts([*facts, ("y", True, ("gravecmb",))])
    assert not panel.apply() and not app.history.calls
    app.tool.reload()
    assert not panel.allow.isChecked()


@pytest.mark.parametrize("title", ["Marks", "Round & scale", "Tabular"])
@pytest.mark.parametrize("locked", ["initial", "after"])
def test_locked_width_targets_are_skipped_or_refused(opened, title, locked):
    pkg = package()
    name = {"Marks": "gravecmb", "Round & scale": "H", "Tabular": "one"}[title]
    layer = pkg.findName(name).findLayer("Regular")
    layer.isLocked = locked == "initial"
    app = opened(pkg, selection=(name,))
    panel = app.panels[title]
    if locked == "initial":
        assert "locked" in rows(panel)[0][2][-1] and not panel.ready()
    else:
        assert panel.ready()
        layer.isLocked = True
    assert not panel.apply()
    assert not app.history.calls and not writes(pkg)


def test_apply_when_selection_changed_while_step_pending_then_asks_again(opened):
    app = opened(selection=("H",))
    panel = app.panels["Round & scale"]
    app.shell.tabs.setCurrentWidget(panel.widget)
    app.selection[:] = ["O"]
    panel.step.setValue(7)
    app.shell.apply_button.click()
    assert not app.history.calls and not writes(app.pkg)
    assert {row[0] for row in rows(panel)} == {"O"}
    assert "apply again" in app.shell.status.text()
    app.shell.apply_button.click()
    assert [call[1] for call in app.history.calls] == [["O"]]


def test_advance_widths_when_opened_then_fly_areas_and_no_own_apply_or_refresh(opened):
    from PySide6.QtWidgets import QPushButton

    from fontlabapp.qt.help import missing_help

    app = opened()
    for t in app.panels.values():
        app.shell.tabs.setCurrentWidget(t.widget)
        expected = ["process"] if type(t).__name__ in ("TablePanel", "ChartPanel") else ["inputs", "process"]
        assert sorted(t.page.areas) == expected, type(t).__name__
        assert missing_help(app.shell.widget) == []
        # The footer twins exist for callers; the shell hides them behind its own bar.
        shown = [
            b.text() for b in t.widget.findChildren(QPushButton) if not b.isHidden()
        ]
        assert not [x for x in shown if x.split()[0] in ("Apply", "Preview", "Refresh")]


def test_refresh_when_nothing_selected_then_bar_drops_the_old_count(opened):
    app = opened()
    panel = next(p for p in app.panels.values() if getattr(p, "grids", None))
    app.shell.tabs.setCurrentWidget(panel.widget)
    panel.reload_view()
    assert app.shell.status.text() == panel.count.text() != ""
    app.selection[:] = []
    app.shell.refresh_button.click()
    assert app.shell.status.text() == "Ready."
