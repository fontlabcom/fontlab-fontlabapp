# this_file: tests/test_background_guard.py
"""Outline writers refuse while the Glyph window shows the background (Issue 280, T57).

With Edit Mask on, FontLab 9.2 checks ``actionMaskEdit`` but still reports the
foreground as the active layer, so a writer would change the hidden layer. The
fakes prove the refusals, not native FontLab behaviour.
"""

from types import SimpleNamespace as NS

import pytest
import test_outline_writer as fow
import test_studio_outline_doctor as fod
import test_studio_transform_studio as fts

import fontlabapp.contours.writer as ow
import fontlabapp.core.edit_guards as guards
import fontlabapp.masters.layers.selection as selection

TEXT = "Edit Mask is on"
qt_transform, studio_qt, ss = fts.qt_transform, fts.studio_qt, fts.ss


@pytest.fixture
def mask(monkeypatch):
    """The Edit Mask action, checked."""
    action = NS(checked=True)
    kind = type("QAction", (), {})
    window = NS(findChild=lambda wanted, name: action if (wanted, name) == (kind, "actionMaskEdit") else None)
    modules = {"fontlab": NS(MainWindow=lambda: window), "PythonQt": NS(QtGui=NS(QAction=kind))}
    monkeypatch.setattr(guards, "_native", modules.__getitem__)
    return action


def test_guard_when_edit_mask_is_checked_then_refuse_and_when_off_then_pass(mask):
    with pytest.raises(ValueError, match=TEXT):
        guards.require_foreground()
    mask.checked = False
    guards.require_foreground()


@pytest.mark.parametrize("window", [None, NS(), NS(findChild=lambda *args: None)])
def test_guard_when_window_or_action_is_missing_then_pass(mask, window):
    guards.require_foreground(NS(MainWindow=lambda: window))


def test_guard_when_outside_fontlab_then_pass():
    guards.require_foreground()


def test_existing_foreground_guard_when_edit_mask_is_on_then_refuse(mask):
    with pytest.raises(ValueError, match=TEXT):
        selection._require_foreground(())
    view = (NS(geometry_view=True),)
    with pytest.raises(ValueError, match="Select the foreground layer first"):
        selection._require_foreground(view)


@pytest.mark.parametrize("mode", ["current", "all", "handles"])
def test_node_duplicator_when_edit_mask_is_on_then_refused_before_the_font_is_read(mask, mode):
    from fontlabapp.contours.nodes.duplicator._capture import capture

    shown = NS(occurrences=(NS(geometry_view=False, package=None, glyph=None, layer=NS(id=1)),))
    with pytest.raises(ValueError, match=TEXT):
        capture(mode, float("inf"), native=NS(), provider=lambda deadline: shown)


def test_collect_when_edit_mask_is_on_then_only_a_background_plan_passes(mask):
    a = fow.glyph("A", {"L": [fow.Shape(fow.SQUARE)]})
    with pytest.raises(ValueError, match=TEXT):
        ow.collect([a], ["L"], fow.planner_with(), fow.NO_FACTS)
    background = {("A", "L"): a.by_master["L"]}
    assert ow.collect([a], ["L"], fow.planner_with(), fow.NO_FACTS, backgrounds=background).work


def test_transform_studio_when_edit_mask_is_on_then_nothing_is_written(mask, qt_transform):
    s = fts.studio()
    planner = fts.scale(fts._model(), 90)
    with pytest.raises(ValueError, match=TEXT):
        s.plan(planner, ["A"])
    assert not s.apply("transform", planner, ["A"])
    assert TEXT in s.status and s.shell.pkg.writes() == []
    mask.checked = False
    assert s.apply("transform", planner, ["A"]), s.status


def test_transform_studio_preview_button_when_edit_mask_is_on_then_status_tells(ss, mask):
    t = fts.tab(ss, 0)
    fts.replace_text(t.glyphs_field, "A")
    t.scale_x.setValue(150)
    fts.click(t, "Preview transform")
    assert TEXT in ss.shell.status.text() and ss.commits == []


def test_outline_doctor_when_edit_mask_is_on_then_fix_refused_but_reports_work(mask):
    d = fod.doctor(fod.font(A=fod.small))
    fix = next(c for c in fod.mod("checks").CHECKS if not c.report)
    report = next(c for c in fod.mod("checks").CHECKS if c.report)
    with pytest.raises(ValueError, match=TEXT):
        d.plan(fix, None, ["A"])
    d.plan(report, None, ["A"])
    assert not d.fix(fix, None, ["A"])


@pytest.mark.parametrize(("module", "write"), [("shadow", "add_shadows"), ("effect", "outline")])
def test_derived_outline_when_edit_mask_is_on_then_refused_before_history(mask, monkeypatch, module, write):
    from importlib import import_module

    import fontlabapp.fontui as fontui

    monkeypatch.setattr(fontui, "outline_generators_backends", lambda: NS(contour_copy=None, qt=None, fontlab=None))
    call = getattr(import_module(f"fontlabapp.studios.derived_glyphs.{module}"), write)
    values = (10, 10) if module == "shadow" else (10,)
    with pytest.raises(ValueError, match=TEXT):
        call([NS(note="")], *values, None, False)


@pytest.mark.parametrize("module", ["tool", "general"])
def test_plugin_edit_when_edit_mask_is_on_then_planner_is_not_called(mask, module):
    from importlib import import_module

    owner = import_module(f"fontlabapp.plugins.{module}")
    kind = owner.ToolContext if module == "tool" else owner.GeneralContext
    with pytest.raises(ValueError, match=TEXT):
        kind.edit(NS(), lambda snap: pytest.fail("planned"), "Move")


def test_filter_when_edit_mask_is_on_then_refused_before_any_read(mask):
    from fontlabapp.plugins.filters import apply

    with pytest.raises(ValueError, match=TEXT):
        apply.plan_filter(None, {}, NS(occurrences=(NS(),)), None, None)
