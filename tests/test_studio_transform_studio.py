# this_file: tests/test_studio_transform_studio.py
"""Transform Studio (Phase D A6): geometry, planners, session writes and the three tabs on offscreen Qt.

Writes are checked for the explicit layers they target and their
``Transform Studio: <action> <subject>`` Undo label (§1.3/§1.4); preview and
read-only paths are checked never to call ``history`` or touch native layers,
while drawing the planned ghost through ``set_overlay``. Hinted layers are
refused until the user ticks "Edit hinted layers anyway" or removes hints.
"""

import importlib
import math
import sys
from types import SimpleNamespace

import pytest
from _contour_fakes import Metrics, NShape, Package, Shell, curve, hint_counts, square
from _studio_pages import check_pages
from _studio_pages import press as click
from _studio_qt import replace_text, studio_qt  # noqa: F401 - fixture
from _vfj import serve_vfj

PKG = "fontlabapp.studios.transform_studio"
TABS = f"{PKG}.tabs"
SESSION = f"{PKG}.session"
APP_LABEL = "Transform Studio"


@pytest.fixture(autouse=True)
def qt_transform(studio_qt, monkeypatch):  # noqa: F811
    """Session and tabs import PythonQt and fontlab lazily; load them on offscreen Qt, then drop them."""
    for name in (TABS, SESSION, f"{PKG}.native"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.setitem(sys.modules, "fontlab", SimpleNamespace(FontMetrics=Metrics))
    monkeypatch.setattr("fontlabapp.hints.postscript.hint_counts", hint_counts)
    studio_qt.stored = serve_vfj(monkeypatch)
    yield studio_qt
    for name in [n for n in sys.modules if n.startswith("fontlabapp.studios.")]:
        sys.modules.pop(name)


def _geo():
    return importlib.import_module(f"{PKG}.geometry")


def _model():
    return importlib.import_module(f"{PKG}.model")


def _session():
    return importlib.import_module(SESSION)


def package(**kwargs):
    pkg = Package(angles={"Regular": -12.0, "Bold": -10.0}, **kwargs)
    pkg.add(
        "A",
        lambda log: (
            [NShape([square(log, selected=(0, 1))], log=log)],
            [("top", 50, 100)],
        ),
    )
    pkg.add("O", lambda log: [NShape([curve(log)], log=log)])
    pkg.add("H", lambda log: [NShape([square(log)], log=log)], hinted=True)
    pkg.add("Z", lambda log: [])
    return pkg


def studio(pkg=None, **kwargs):
    made = _session().Studio(
        Shell(pkg if pkg is not None else package()), metrics=Metrics, **kwargs
    )
    made.reload()
    return made


def layer_of(pkg, name, master="Regular"):
    native = importlib.import_module(f"{PKG}.native")
    return native.snapshot(pkg.layer(name, master))


# Geometry -----------------------------------------------------------------
def test_geometry_when_affine_helpers_then_compose_and_invert():
    g = _geo()
    m = g.concat(g.rotation(90), g.translate(10, 0))
    x, y = g.apply(m, 1, 0)
    assert (round(x, 9), round(y, 9)) == (10, 1)
    back = g.apply(g.invert(m), x, y)
    assert (round(back[0], 9), round(back[1], 9)) == (1, 0)
    assert (
        g.is_identity(g.IDENTITY)
        and g.is_translation(g.translate(3, 4))
        and not g.is_translation(m)
    )
    assert g.finite(1, 2) and not g.finite(1, math.inf)
    assert g.apply(g.about((2, 0, 0, 2, 0, 0), 10, 10), 10, 10) == (10, 10)
    assert g.subject(["A", "A"]) == "A" and g.subject(["A", "B"]) == "2 glyphs"
    assert g.plural(1, "node") == "1 node" and g.plural(2, "node") == "2 nodes"
    with pytest.raises(ValueError):
        g.invert((0, 0, 0, 0, 0, 0))


def test_geometry_when_curves_then_ink_box_uses_extrema():
    g = _geo()
    N = g.Node
    cubic = g.Contour((N(0, 0), N(0, 100, False), N(100, 100, False), N(100, 0)))
    quad = g.Contour((N(0, 0), N(50, 100, False), N(100, 0)), tt=True)
    for contour in (cubic, quad):
        x, y, w, h = g.layer_ink(g.Layer(shapes=(g.Shape(contours=(contour,)),)))
        assert (x, y, w) == (0, 0, 100) and 49 < h < 76
    component = g.Shape(matrix=g.translate(10, 0), component=True, box=(0, 0, 10, 10))
    assert g.corners(component)[0] == (10, 0) and g.corners(g.Shape()) == []
    assert (
        g.layer_ink(g.Layer()) is None
        and g.layer_ink(g.Layer(shapes=(component,))) is None
    )


def test_geometry_when_simulated_then_ghost_and_verify_report_differences():
    g = _geo()
    N = g.Node
    layer = g.Layer(shapes=(g.Shape(contours=(g.Contour((N(0, 0), N(10, 0), N(10, 10), N(0, 10))),)),),
                    anchors=(("top", 5, 10),), advance=20)  # fmt: skip
    steps = [("node", 0, 0, 0, 1, 1, True), ("remove", 0, 0, (3,), 3), ("anchor", 0, 6, 11), ("advance", 30),
             ("shape", 0, g.translate(5, 0), True)]  # fmt: skip
    after = g.simulate(layer, steps)
    assert [(n.x, n.y) for n in after.shapes[0].contours[0].nodes] == [
        (6, 1),
        (15, 0),
        (15, 10),
    ]
    assert after.anchors == (("top", 6, 11),) and after.advance == 30
    overlay = g.ghost(after)
    assert len(overlay.contours) == 1 and len(overlay.contours[0].points) == 3
    assert g.verify("A", after, after, steps) == []
    problems = g.verify("A", after, layer, steps)
    assert any("node count" in p for p in problems) and any(
        "anchor top" in p for p in problems
    )
    assert any("advance" in p for p in problems)


@pytest.mark.parametrize("linked", [False, True])
def test_apply_when_scaled_nodes_round_then_check_each_local_axis(linked):
    from PySide6.QtGui import QTransform

    pkg = Package()
    pkg.add("R", lambda log: [NShape([square(log, rounding=True)], log=log)])
    layer = pkg.layer("R")
    layer.shapes[0].transform = QTransform(2, 0, 1, 3, 5, 6)
    if linked:
        layer.metricsLeft = "=H"

    def move(name, master, snap):
        return [_geo().Change("n", "", "", (("node", 0, 0, 0, 2.5, -1.5, None),))]

    s = studio(pkg)
    assert s.apply("nudge", move, ["R"]), s.status
    assert (layer.nodes()[0].x, layer.nodes()[0].y) == (2, -2)


def test_apply_when_scaled_down_then_glyph_distance_cannot_hide_local_damage(monkeypatch):
    from PySide6.QtGui import QTransform

    pkg = package()
    layer = pkg.layer("A")
    layer.shapes[0].transform = QTransform.fromScale(0.25, 0.25)
    native = importlib.import_module(f"{PKG}.native")
    monkeypatch.setattr(native, "write", lambda layer, steps: None)

    def move(name, master, snap):
        return [_geo().Change("n", "", "", (("node", 0, 0, 0, 0.51, 0, None),))]

    s = studio(pkg)
    assert not s.apply("nudge", move, ["A"])
    assert "rounding tolerance" in s.status


def test_anchor_steps_when_moved_near_origin_then_problem():
    g = _geo()
    layer = g.Layer(anchors=(("top", 1, 1),))
    steps, problem = g.anchor_steps(layer, g.translate(-1, -1))
    assert steps and problem
    assert g.anchor_steps(layer, g.translate(10, 0)) == ([("anchor", 0, 11, 1)], "")


# Model --------------------------------------------------------------------
def test_linear_when_flat_or_infinite_then_errors():
    m = _model()
    assert m.linear(100, 100, 0, 0)[:4] == (1, 0, 0, 1)
    with pytest.raises(ValueError, match="flatten"):
        m.linear(0, 100, 0, 0)
    with pytest.raises(ValueError):
        m.linear(math.nan, 100, 0, 0)
    with pytest.raises(ValueError, match="finite"):
        m.rotation_linear(math.inf)
    assert m.rotation_linear(0)[:4] == (1, 0, 0, 1)


def test_transform_planner_when_each_origin_then_shape_matrix_about_origin():
    g, m = _geo(), _model()
    N = g.Node
    shape = g.Shape(contours=(g.Contour((N(0, 0), N(100, 0), N(100, 100), N(0, 100))),))
    layer = g.Layer(shapes=(shape,), anchors=(("top", 50, 100),), advance=300)
    assert m.origin_of(layer, 0) == (50, 50) and m.origin_of(layer, 1) == (0, 0)
    assert m.origin_of(layer, 2) == (0, 0) and m.origin_of(layer, 3) == (150, 0)
    assert m.origin_of(g.Layer(), 0) is None
    rows = m.transform_planner_changes(layer, m.linear(200, 200, 0, 0), 0, (0, 0), True)
    shape_step = next(s for s in rows[0].edit if s[0] == "shape")
    assert g.apply(shape_step[2], 50, 50) == (50, 50) and shape_step[3] is True
    assert ("anchor", 0, 50.0, 150.0) in rows[0].edit
    moved = m.transform_planner_changes(
        layer, m.linear(100, 100, 0, 0), 2, (10, 0), False
    )
    assert [s for s in moved[0].edit if s[0] == "anchor"] == []
    assert (
        m.transform_planner_changes(layer, m.linear(100, 100, 0, 0), 2, (0, 0), True)
        == []
    )
    assert (
        m.transform_planner_changes(
            g.Layer(), m.linear(200, 100, 0, 0), 0, (0, 0), True
        )
        == m.EMPTY_NOTE
    )


def test_transform_changes_when_component_shared_or_scaled_then_all_composed():
    """I2: shared and scaled/rotated own outlines move with the glyph (composed, not kept)."""
    g = _geo()
    N = g.Node
    outline = g.Contour((N(0, 0), N(10, 0), N(10, 10)))
    layer = g.Layer(shapes=(g.Shape(component=True, box=(0, 0, 10, 10)),
                            g.Shape(contours=(outline,), shared=True),
                            g.Shape(matrix=(2, 0, 0, 2, 0, 0), contours=(outline,)),
                            g.Shape(contours=(outline,), locked=True)))  # fmt: skip
    move = g.translate(5, 0)
    rows = g.transform_changes(layer, move, False, "move")
    assert not any("kept" in r.new for r in rows), "no shape may be left untransformed"
    shapes = {s[1]: s for r in rows for s in (r.edit or ()) if s[0] == "shape"}
    assert set(shapes) == {0, 1, 2, 3}
    assert shapes[1] == ("shape", 1, g.concat(g.IDENTITY, move), False)
    assert shapes[2] == ("shape", 2, g.concat((2, 0, 0, 2, 0, 0), move), False)
    assert shapes[3][3] is True and shapes[0][3] is False
    after = g.simulate(layer, [s for r in rows for s in (r.edit or ())])
    before_pts = [g.glyph_points(sh) for sh in layer.shapes[1:]]
    after_pts = [g.glyph_points(sh) for sh in after.shapes[1:]]
    for old, new in zip(before_pts, after_pts):
        assert [(x + 5, y) for x, y, *_ in old] == [(x, y) for x, y, *_ in new]
    assert g.verify("t", after, after, [s for r in rows for s in (r.edit or ())]) == []


def test_origin_when_pure_composite_then_component_box_used():
    """I3: the origin box includes components, like layer.boundingBox."""
    g, m = _geo(), _model()
    layer = g.Layer(shapes=(g.Shape(component=True, box=(100, 0, 300, 200)),))
    assert m.origin_of(layer, 0) == (200.0, 100.0)
    assert m.origin_of(layer, 1) == (100.0, 0.0)
    rows = m.transform_planner_changes(
        layer, m.linear(200, 200, 0, 0), 0, (0, 0), False
    )
    steps = [s for r in rows for s in (r.edit or ())]
    assert steps and steps[0][0] == "shape" and steps[0][3] is False
    assert g.apply(steps[0][2], 200, 100) == (200, 100), "box centre stays fixed"
    mixed = g.Layer(shapes=(g.Shape(component=True, box=(100, 0, 300, 200)),
                            g.Shape(contours=(g.Contour((g.Node(0, 0), g.Node(10, 0), g.Node(10, 400))),))))  # fmt: skip
    assert m.layer_box(mixed) == (0, 0, 300, 400)
    assert m.layer_box(g.Layer()) is None


def test_smart_slant_when_scaled_own_shape_then_composed_without_type_error():
    """I4: a scaled own shape used to raise TypeError (None + tuple) at model.py:161."""
    g, m = _geo(), _model()
    N = g.Node
    square = g.Contour((N(0, 0), N(50, 0), N(50, 100), N(0, 100)))
    layer = g.Layer(
        shapes=(g.Shape(matrix=(2, 0, 0, 2, 0, 0), contours=(square,)),), advance=200
    )
    rows = m.smart_changes(layer, 10, True, False)
    assert isinstance(rows, list)
    steps = [s for r in rows for s in (r.edit or ())]
    assert any(s[0] == "shape" and s[3] is False for s in steps)
    assert any(s[0] == "advance" for s in steps)
    assert [r.name for r in rows] == ["outline", "advance"]


def test_slant_when_pivot_and_angle_then_shear_about_pivot():
    g, m = _geo(), _model()
    N = g.Node
    layer = g.Layer(shapes=(g.Shape(contours=(g.Contour((N(0, 0), N(100, 0), N(100, 200), N(0, 200))),)),),
                    anchors=(("top", 50, 200),), advance=200)  # fmt: skip
    matrix = m.slant_matrix(10, 100)
    assert g.apply(matrix, 0, 100) == (0, 100)
    rows = m.slant_changes(layer, 10, 100, True)
    assert rows and any(s[0] == "anchor" for s in rows[0].edit)
    with pytest.raises(ValueError):
        m.slant_matrix(89, 0)
    assert m.slant_changes(layer, 0, 0, True) == []


def test_smart_slant_when_sidebearings_then_advance_adjusts():
    g, m = _geo(), _model()
    N = g.Node
    layer = g.Layer(shapes=(g.Shape(contours=(g.Contour((N(50, 0), N(150, 0), N(150, 200), N(50, 200))),)),),
                    advance=200)  # fmt: skip
    rows = m.smart_changes(layer, 10, True, False)
    steps = [s for r in rows for s in (r.edit or ())]
    assert any(s[0] == "advance" for s in steps)
    plain = [
        s for r in m.smart_changes(layer, 10, False, False) for s in (r.edit or ())
    ]
    assert not any(s[0] == "advance" for s in plain)
    with pytest.raises(ValueError):
        m.smart_check(85)
    assert isinstance(m.smart_changes(g.Layer(), 10, True, False), (str, list))


def test_selection_changes_when_nodes_selected_then_rotate_about_their_centre():
    g, m = _geo(), _model()
    N = g.Node
    contour = g.Contour(
        (N(0, 0, selected=True), N(100, 0, selected=True), N(100, 100), N(0, 100))
    )
    layer = g.Layer(shapes=(g.Shape(contours=(contour,)),))
    rows = m.selection_changes(layer, m.REFLECTIONS["horizontal"])
    moved = {s[3]: (s[4], s[5]) for r in rows for s in (r.edit or ()) if s[0] == "node"}
    assert moved == {0: (100, 0), 1: (0, 0)}
    assert m.selection_changes(g.Layer(shapes=(g.Shape(contours=(contour._replace(nodes=(N(0, 0),)),)),)),
                               m.rotation_linear(10)) == []  # fmt: skip
    component = g.Shape(component=True, selected=True, box=(0, 0, 10, 10))
    rotated = m.selection_changes(g.Layer(shapes=(component,)), m.rotation_linear(90))
    assert any(s[0] == "shape" for r in rotated for s in (r.edit or ()))


# Native -------------------------------------------------------------------
def test_native_when_snapshot_and_write_then_round_trip():
    native = importlib.import_module(f"{PKG}.native")
    g = _geo()
    pkg = package()
    layer = pkg.layer("A")
    snap = native.snapshot(layer)
    assert (
        snap.anchors == (("top", 50.0, 100.0),)
        and snap.shapes[0].contours[0].nodes[0].selected
    )
    native.write(layer, (("node", 0, 0, 0, 5, 6, True), ("anchor", 0, 1, 2), ("advance", 600),
                         ("remove", 0, 0, (3,), 3), ("shape", 0, g.translate(10, 0), True)))  # fmt: skip
    after = native.snapshot(layer)
    assert [(n.x, n.y) for n in after.shapes[0].contours[0].nodes][:2] == [
        (15, 6),
        (110, 0),
    ]
    assert after.anchors == (("top", 1.0, 2.0),) and after.advance == 600
    assert ("changed",) in pkg.log and ("bake",) in pkg.log
    assert native.matrix_of(None) == g.IDENTITY


# Session ------------------------------------------------------------------
def scale(m, sx=200):
    return lambda name, master, snap: m.transform_planner_changes(
        snap, m.linear(sx, 100, 0, 0), 2, (0, 0), True
    )


def test_apply_when_scaled_then_one_labelled_step_on_explicit_layer():
    m, s = _model(), studio()
    assert s.apply("transform", scale(m), ["A"])
    assert s.shell.calls == [
        ("Transform Studio: transform A", ["A"], [("A", "Regular")])
    ]
    after = layer_of(s.shell.pkg, "A")
    assert after.shapes[0].contours[0].nodes[1].x == 200 and after.anchors == (
        ("top", 100.0, 100.0),
    )
    assert layer_of(s.shell.pkg, "A", "Bold").shapes[0].contours[0].nodes[1].x == 100
    assert s.apply("transform", scale(m), ["A", "O"], all_masters=True)
    assert s.status == "Transformed 4 layers in 2 glyphs."
    assert s.shell.calls[-1] == ("Transform Studio: transform 2 glyphs", ["A", "O"],
                                 [("A", "Regular"), ("A", "Bold"), ("O", "Regular"), ("O", "Bold")])  # fmt: skip


def test_apply_when_shared_and_scaled_outlines_then_whole_glyph_composed():
    """I2 regression: shared and scaled own outlines get the composed transform; read-back passes."""
    from PySide6.QtGui import QTransform

    m, g, native = _model(), _geo(), importlib.import_module(f"{PKG}.native")
    pkg = package()
    pkg.add("S", lambda log: [NShape([square(log)], log=log),
                              NShape([square(log)], refs=2, log=log),
                              NShape([square(log)], transform=QTransform(2, 0, 0, 2, 0, 0), log=log)])  # fmt: skip
    s = studio(pkg)
    move = lambda name, master, snap: m.transform_planner_changes(  # noqa: E731
        snap, m.linear(100, 100, 0, 0), 2, (30, 0), False
    )
    assert s.apply("transform", move, ["S"])
    assert s.shell.calls[-1] == (
        "Transform Studio: transform S",
        ["S"],
        [("S", "Regular")],
    )
    after = native.snapshot(pkg.layer("S"))
    assert (
        after.shapes[0].matrix == g.IDENTITY
        and after.shapes[0].contours[0].nodes[0].x == 30
    )
    assert after.shapes[1].matrix == g.translate(30, 0), (
        "shared outline composed, nodes untouched"
    )
    assert after.shapes[1].contours[0].nodes[0].x == 0
    assert after.shapes[2].matrix == (2, 0, 0, 2, 30, 0), "scaled outline composed"
    assert "Partly" not in s.shell.status.text()


def test_plan_when_previewed_then_no_history_and_no_native_write():
    m, s = _model(), studio()
    seen = []
    s.preview = SimpleNamespace(
        set_overlay=seen.append, load=lambda *a: None, refresh=lambda: None
    )
    s.set_glyphs(["A"])
    rows = s.plan(scale(m), all_masters=True)
    assert len(rows) == 2 and s.shell.calls == [] and s.shell.pkg.writes() == []
    overlay = s.ghost(rows)
    assert seen == [overlay] and overlay.contours[0].points[1].x == 200
    s.set_glyphs(["Z"])
    assert s.ghost(s.plan(scale(m))) is None and seen[-1] is None


def test_apply_when_hinted_then_refused_until_opt_in_or_hints_removed():
    m, s = _model(), studio()
    assert not s.apply("transform", scale(m), ["H"])
    assert "Edit hinted layers anyway" in s.status and s.shell.calls == []
    assert s.apply("transform", scale(m), ["H"], allow_hinted=True)
    assert s.shell.calls[-1][0] == "Transform Studio: transform H"
    s2 = studio()
    s2._commit = lambda label, layers, glyphs, mutate, read_back: (
        s2.shell.calls.append((label,)),
        mutate(),
    )
    assert s2.remove_hints(["H"], all_masters=True) == 2
    assert (
        s2.remove_hints(["A"]) == 0
        and s2.status == f"{APP_LABEL}: no PostScript hints removed."
    )


def test_remove_hints_when_later_glyph_missing_then_no_history():
    s = studio()
    s.set_glyphs(["H", "A"])
    del s.shell.pkg.glyphs["A"]
    assert s.remove_hints() == 0
    assert not s.shell.calls and s.shell.pkg.layer("H").hasHints
    assert "Glyph A" in s.status


@pytest.mark.parametrize("failure", ["error", "refused"])
def test_remove_hints_when_second_step_fails_then_report_first(failure):
    s = studio()
    history = s.shell.history

    def fail_second(*args, **kwargs):
        if s.shell.calls:
            if failure == "error":
                raise RuntimeError("Cannot edit Bold")
            s.shell.set_status("Cannot edit Bold")
            return None
        return history(*args, **kwargs)

    s.shell.history = fail_second
    assert s.remove_hints(["H"], all_masters=True) == 1
    assert not s.shell.pkg.layer("H").hasHints and s.shell.pkg.layer("H", "Bold").hasHints
    assert "1 layer" in s.status and "Cannot edit Bold" in s.status
    assert "Undo" in s.status


def test_remove_hints_when_next_layer_locks_during_history_then_stop():
    s = studio()
    history = s.shell.history
    bold = s.shell.pkg.layer("H", "Bold")

    def lock_bold(*args, **kwargs):
        result = history(*args, **kwargs)
        bold.isLocked = True
        return result

    s.shell.history = lock_bold
    assert s.remove_hints(["H"], all_masters=True) == 1
    assert s.shell.operations == ["marks"], "hints cannot move the left side"
    assert bold.hasHints and len(s.shell.calls) == 1
    assert "Bold" in s.status and "Undo" in s.status


@pytest.mark.parametrize("reason", ["hinted", "locked"])
def test_apply_when_skipped_master_has_origin_problem_then_edit_only_regular(reason):
    s = studio()
    bold = s.shell.pkg.layer("A", "Bold")
    bold.anchors[0].point._x = 30
    if reason == "locked":
        bold.shapes[0].contentLocked = True
    else:
        bold.hasHints = True

    def move(name, master, snap):
        return _geo().transform_changes(snap, _geo().translate(-30, -100), True, "Move")

    assert s.apply("transform", move, ["A"], all_masters=True), s.status
    assert s.shell.calls[0][2] == [("A", "Regular")]
    assert bold.anchors[0].point.x() == 30


def test_apply_when_some_layers_protected_then_skip_and_name_them():
    m, s = _model(), studio()
    pkg = s.shell.pkg
    object.__setattr__(pkg.layer("A"), "isLocked", True)
    pkg.layer("O").shapes[0].contentLocked = True
    pkg.add("U", lambda log: [NShape([square(log)], log=log)], auto=True)
    assert not s.apply("transform", scale(m), ["A", "O", "U"])
    assert not s.shell.calls and all(f"{name} (Regular)" in s.status for name in "AOU")
    assert s.apply("transform", scale(m), ["A", "O", "U"], all_masters=True)
    assert s.shell.calls[-1][2] == [("A", "Bold"), ("O", "Bold")]
    assert all(f"{name} (Regular)" in s.status for name in "AOU")


def test_apply_when_missing_auto_empty_or_errors_then_notes_and_no_write():
    m, s = _model(), studio()
    pkg = s.shell.pkg
    pkg.add("Q", lambda log: [NShape([square(log)], log=log)], masters=["Regular"])
    pkg.add("U", lambda log: [NShape([square(log)], log=log)], auto=True)
    rows = s.plan(scale(m), ["Q", "U", "Z"], all_masters=True)
    notes = {(r.glyph, r.master): r.note for r in rows}
    assert (
        notes[("Q", "Bold")] == _session().MISSING_NOTE
        and notes[("U", "Regular")] == _session().AUTO_NOTE
    )
    centre = lambda name, master, snap: m.transform_planner_changes(  # noqa: E731
        snap, m.linear(200, 100, 0, 0), 0, (0, 0), True
    )
    assert s.plan(centre, ["Z"])[0].note == m.EMPTY_NOTE
    assert (
        not s.apply("transform", scale(m), ["Z"])
        and s.status == f"{APP_LABEL}: no change."
    )
    assert (
        not s.apply("transform", scale(m), ["Nope"])
        and s.status == f"{APP_LABEL}: Glyph Nope is not in the font."
    )
    problem = lambda name, master, snap: [  # noqa: E731
        _geo().Change("x", "", "", (("advance", 1),), problem="bad")
    ]
    assert (
        not s.apply("transform", problem, ["A"])
        and s.status == f"{APP_LABEL}: refused. A (Regular): bad"
    )
    s.shell.refuse = True
    assert (
        not s.apply("transform", scale(m), ["A"])
        and s.shell.calls[-1][0] == "Transform Studio: transform A"
    )
    with pytest.raises(ValueError, match="glyph"):
        s.plan(scale(m), [])


def test_apply_when_native_drops_a_write_then_partly_applied(monkeypatch):
    pkg = Package()
    pkg.add(
        "R", lambda log: [NShape([square(log, rounding=True, selected=(0,))], log=log)]
    )
    s = studio(pkg)
    planner = lambda name, master, snap: [  # noqa: E731
        _geo().Change("n", "", "", (("node", 0, 0, 0, 0.3, 0.0, None),))
    ]
    assert s.apply(
        "nudge", planner, ["R"]
    )  # sub-unit rounding stays inside the 0.5-unit read-back tolerance
    moved = lambda name, master, snap: [  # noqa: E731
        _geo().Change("n", "", "", (("node", 0, 0, 1, 7.0, 0.0, None),))
    ]
    monkeypatch.setattr(
        importlib.import_module(f"{PKG}.native"), "write", lambda layer, steps: None
    )
    assert not s.apply("nudge", moved, ["R"])
    assert (
        s.status.startswith("Partly applied: R (Regular)")
        and "Undo" in s.status
    )


def test_studio_when_no_font_then_says_so():
    s = _session().Studio(Shell(None))
    s.reload()
    assert s.shell.statuses[-1] == _session().NO_FONT
    with pytest.raises(ValueError):
        s.targets(False)
    assert not s.apply("transform", lambda *a: [], ["A"])


def test_studio_reads_when_masters_switch_then_restored():
    s = studio()
    assert s.italic_angle() == -12.0 and s.x_height("Bold") == 500.0
    assert s.italic_angles(["Bold", "Regular"]) == {"Bold": -10.0, "Regular": -12.0}
    assert s.shell.pkg.master == "Regular"
    s.shell.pkg.master = "Bold"
    assert (
        s.italic_angles(["Regular"]) == {"Regular": -12.0}
        and s.shell.pkg.master == "Bold"
    )
    s2 = _session().Studio(Shell(package()), selection=lambda: ["A", "A", "O"])
    assert s2.use_selection() == ["A", "O"]


def test_default_readers_when_called_then_use_scripting_and_metrics(monkeypatch):
    session = _session()
    monkeypatch.setattr(
        "fontlabapp.core.scripting.names_selected_names", lambda: ["B"], raising=False
    )
    assert session._selection() == ["B"]
    assert session._metrics(None, "Bold").xHeight == 500


# Qt tabs ------------------------------------------------------------------
@pytest.fixture
def ss(studio_qt, monkeypatch):  # noqa: F811
    from PySide6.QtWidgets import QWidget

    import fontlabapp.core.edit_guards as guards
    import fontlabapp.core.history.glyphs as history

    studios = importlib.import_module(PKG)
    commits = []

    def commit(title, layers, glyphs, mutate, **kwargs):
        commits.append(
            (
                title,
                [(layer.glyph, layer.master) for layer in layers],
                [g.name for g in glyphs],
            )
        )
        mutate()
        for layer in layers:
            layer.update()
        problems = tuple(kwargs["read_back"]()) if kwargs.get("read_back") else ()
        return SimpleNamespace(pending_note="", mismatches=problems)

    monkeypatch.setattr(guards, "require_history_scope", lambda glyphs, **k: None)
    monkeypatch.setattr(
        history, "scan_auto_facts", lambda package: SimpleNamespace(users={})
    )
    monkeypatch.setattr(history, "commit", commit)

    class QtPreview(QWidget):
        def __init__(self):
            super().__init__()
            self.calls = []

        def load(self, *args):
            self.calls.append(("load", *args))

        def refresh(self):
            self.calls.append(("refresh",))

        def set_overlay(self, overlay):
            self.calls.append(("set_overlay", overlay))

        def highlight(self, **kwargs):
            self.calls.append(("highlight", kwargs))

    monkeypatch.setattr("fontlabapp.core.scripting.names_selected_names", lambda: ["A"])
    pkg, preview = package(), QtPreview()
    active = SimpleNamespace(pkg=pkg)
    shell = studios.show(
        package=lambda: active.pkg.fresh(),
        font=lambda: active.pkg,
        preview=lambda shell, studio: preview,
    )
    studio_qt.owned.append(shell)
    shell.transform_studio._metrics = Metrics
    yield SimpleNamespace(shell=shell, studio=shell.transform_studio, pkg=pkg, active=active, preview=preview, commits=commits,
                          tabs=sys.modules[TABS], studios=studios)  # fmt: skip


def tab(ss, index):
    return next(
        view.__self__
        for view in ss.studio.views
        if isinstance(view.__self__, ss.tabs.TAB_CLASSES[index][1])
    )


def overlays(ss):
    return [c[1] for c in ss.preview.calls if c[0] == "set_overlay"]


def test_show_when_built_then_three_tabs(ss):
    assert ss.studios.TAB_TITLES == ("Transform", "Slant", "Rotate & reflect")
    assert len(ss.studio.views) == 3 and ss.shell.preview is ss.preview
    assert tab(ss, 0).master_input.names() == ["Regular"]
    check_pages(ss.shell, [tab(ss, i) for i in range(3)], ["inputs process extras"] * 3)
    assert ss.studios.studio_for(ss.shell) is ss.studio


def test_show_when_font_switches_before_preview_then_neither_font_changes(ss):
    t = tab(ss, 0)
    t.move_x.setValue(20)
    ss.active.pkg = package()
    click(t, "Preview transform")
    click(t, "Transform")
    assert not ss.commits and not ss.active.pkg.writes() and not ss.pkg.writes()
    assert ss.studio.font() == ss.pkg
    ss.active.pkg = ss.pkg
    click(t, "Preview transform")
    click(t, "Transform")
    assert len(ss.commits) == 1 and ss.pkg.layer("A").nodes()[0].x == 20


def test_transform_tab_when_preview_then_ghost_and_apply_labelled(ss):
    t = tab(ss, 0)
    replace_text(t.glyphs_field, "A")
    assert t.targets.original is None
    t.scale_x.setValue(150)
    t.origin.setCurrentIndex(2)
    click(t, "Preview transform")
    assert ss.commits == [] and ss.pkg.writes() == []
    assert ss.shell.status.text() == f"{APP_LABEL}: 1 proposed change across 1 layer."
    assert (
        overlays(ss)[-1] is not None and overlays(ss)[-1].contours[0].points[1].x == 150
    )
    click(t, "Transform")
    assert ss.commits == [("Transform Studio: transform A", [("A", "Regular")], ["A"])]
    assert overlays(ss)[-1] is None and ("refresh",) in ss.preview.calls
    t.scale_x.setValue(0)
    assert (
        t.scale_x.value() == 1
    )  # the 1% floor keeps the original's flatten refusal unreachable from the UI


def test_action_when_changed_after_preview_then_old_rows_and_ghost_are_gone(ss):
    t = next(t for t in (tab(ss, i) for i in range(6)) if hasattr(t, "operation_box"))
    t.show_rows([])
    t.table.set_rows([("A", "Regular", tuple("x" for _ in t.COLUMNS[2:]))])
    before = len(overlays(ss))
    t.operation_box.setCurrentIndex(1)
    assert t.table.rows == [] or len(t.table.rows) == 0
    assert len(overlays(ss)) == before + 1 and overlays(ss)[-1] is None


def test_preview_when_first_glyph_hinted_then_no_ghost_and_one_layer(ss):
    t = tab(ss, 0)
    replace_text(t.glyphs_field, "H A")
    t.move_x.setValue(20)
    click(t, "Preview transform")
    assert overlays(ss)[-1] is None
    assert "1 proposed change across 1 layer." in ss.studio.status
    assert "Skipped: H (Regular)" in ss.studio.status
    click(t, "Transform")
    assert ss.commits == [("Transform Studio: transform A", [("A", "Regular")], ["A"])]


def test_transform_when_skipped_layer_loses_hints_then_refuse_batch(ss):
    t = tab(ss, 0)
    replace_text(t.glyphs_field, "A H")
    t.move_x.setValue(20)
    click(t, "Preview transform")
    assert ss.studio.rows[1].note
    ss.pkg.layer("H").removeHints()
    click(t, "Transform")
    assert not ss.commits and not ss.pkg.writes()
    assert "Preview again" in ss.shell.status.text()


@pytest.mark.parametrize(
    "index, action", [(0, "transform"), (1, "slant"), (1, "smart slant")]
)
def test_whole_layer_when_outline_changed_after_preview_then_refuse(ss, index, action):
    t = tab(ss, index)
    if index == 0:
        t.scale_x.setValue(150)
    click(t, f"Preview {action}")
    assert overlays(ss)[-1] is not None
    ss.pkg.layer("A").nodes()[1].x = 240
    ss.pkg.log.clear()
    click(t, action.capitalize())
    assert not ss.commits and not ss.pkg.writes()
    assert "Preview again" in ss.shell.status.text()


def test_transform_tab_when_hinted_then_refused_then_opt_in(ss):
    t = tab(ss, 0)
    replace_text(t.glyphs_field, "H")
    t.move_x.setValue(10)
    t.origin.setCurrentIndex(2)
    click(t, "Transform")
    assert ss.commits == [] and "Edit hinted layers anyway" in ss.shell.status.text()
    t.allow_hinted.setChecked(True)
    click(t, "Transform")
    assert ss.commits[-1][0] == "Transform Studio: transform H"


def test_slant_tab_when_italic_and_smart_then_labelled_steps(ss):
    t = tab(ss, 1)
    replace_text(t.glyphs_field, "A")
    assert t.targets.original is None
    t.refresh()
    assert t.italic.text() == "Italic angle (-12°)" and t.italic.isEnabled()
    t.italic.click()
    assert t.angle.value() == 12
    click(t, "Preview slant")
    assert ss.commits == [] and overlays(ss)[-1] is not None
    t.all_masters.setChecked(True)
    click(t, "Slant")
    assert not ss.commits and "Preview again" in ss.shell.status.text()
    click(t, "Preview slant")
    click(t, "Slant")
    assert ss.commits[-1] == (
        "Transform Studio: slant A",
        [("A", "Regular"), ("A", "Bold")],
        ["A"],
    )
    t.sidebearings.setChecked(True)
    click(t, "Preview smart slant")
    click(t, "Smart slant")
    assert ss.commits[-1][0] == "Transform Studio: smart slant A"
    ss.pkg.angles["Regular"] = 0.0
    t.refresh()
    assert not t.italic.isEnabled()


def test_rotation_and_transform_when_all_attached_then_nothing_is_written(
    ss, monkeypatch
):
    from fontlabapp.core import scripting

    layer = ss.pkg.layer("A")
    shape = NShape(component=True, selected=True, box=(0, 0, 10, 10), log=ss.pkg.log)
    shape.id = 21
    layer.shapes[:] = [shape]
    reads = []

    def attached(package, glyph, target):
        reads.append((package, glyph.name, target))
        return {21}

    monkeypatch.setattr(scripting, "attached_component_ids", attached)
    t = tab(ss, 2)
    click(t, "Preview rotation")
    assert reads == [(ss.pkg, "A", layer)]
    assert t.records[0][2][-1] == "Attached by anchors: move the anchor instead."
    assert (
        ss.shell.status.text()
        == "All components are attached by anchors. Move the anchors instead."
    )
    for write in t.targets.writes:
        if write is not t.remove_hints_button:
            assert not write.isEnabled()
            button = ss.shell.apply_button if write is t.gate else write
            assert not button.isEnabled()
            assert "attached by anchors" in button.statusTip()
    assert t.remove_hints_button.isEnabled()
    click(t, "45° CW")
    assert not ss.commits and shape.transform is None
    whole = tab(ss, 0)
    whole.master_input.set_current("Bold")
    assert t.master_input.current() == "Bold" and t.targets.writes[0].isEnabled()
    whole.master_input.set_current("Regular")
    whole.move_x.setValue(20)
    click(whole, "Transform")
    assert shape.transform is None, "FontLab places attached components itself"
    assert "attached components follow their base glyphs" in whole.records[0][2][-1]
    click(t, "Preview rotation")
    assert not t.targets.writes[0].isEnabled()
    replace_text(t.glyphs_field, "O")
    assert all(button.isEnabled() for button in t.targets.writes)


def test_all_attached_stays_disabled_when_browsing_another_preview_master(
    ss, monkeypatch
):
    from fontlabapp.core import scripting

    for index, master in enumerate(ss.pkg.masters):
        shape = NShape(
            component=True, selected=True, box=(0, 0, 10, 10), log=ss.pkg.log
        )
        shape.id = index
        ss.pkg.layer("A", master).shapes[:] = [shape]
    monkeypatch.setattr(scripting, "attached_component_ids", lambda *args: {0, 1})
    t = tab(ss, 2)
    t.all_masters.setChecked(True)
    click(t, "Preview rotation")
    assert not t.targets.writes[0].isEnabled()
    t.row_chosen("A", "Bold")
    assert not t.targets.writes[0].isEnabled()


def test_reflection_when_mixed_then_attached_shape_excluded_from_pivot_and_write(
    ss, monkeypatch
):
    from fontlabapp.core import scripting

    shape = NShape(component=True, selected=True, box=(400, 0, 10, 10), log=ss.pkg.log)
    shape.id = 21
    ss.pkg.layer("A").shapes.append(shape)
    monkeypatch.setattr(scripting, "attached_component_ids", lambda *args: {21})
    t = tab(ss, 2)
    click(t, "Reflect horizontal")
    assert shape.transform is None
    assert len(ss.commits) == 1
    assert ss.pkg.layer("A").shapes[0].contours[0].nodes()[0].x == 100
    assert any(
        r[2][-1] == "Attached by anchors: move the anchor instead." for r in t.records
    )


def test_reflection_when_mark_detaches_after_preview_then_require_new_preview(
    ss, monkeypatch
):
    from fontlabapp.core import scripting

    layer = ss.pkg.layer("A")
    shape = NShape(component=True, selected=True, box=(400, 0, 10, 10), log=ss.pkg.log)
    shape.id = 21
    layer.shapes.append(shape)
    attached = {21}
    monkeypatch.setattr(scripting, "attached_component_ids", lambda *args: attached)
    t = tab(ss, 2)
    click(t, "Preview horizontal reflection")
    attached.clear()
    click(t, "Reflect horizontal")
    assert not ss.commits and shape.transform is None
    assert "preview" in ss.shell.status.text().lower()
    click(t, "Preview horizontal reflection")
    click(t, "Reflect horizontal")
    assert len(ss.commits) == 1 and shape.transform is not None
    assert layer.shapes[0].contours[0].nodes()[0].x == 410


@pytest.mark.parametrize("kind", ["outline", "component", "attached"])
def test_rotate_when_other_shape_locked_then_only_selection_moves(ss, monkeypatch, kind):
    from fontlabapp.core import scripting

    layer = ss.pkg.layer("A")
    other = NShape(
        [square(ss.pkg.log)] if kind == "outline" else [],
        component=kind != "outline", selected=kind == "attached",
        locked=True, log=ss.pkg.log,
    )
    layer.shapes.append(other)
    monkeypatch.setattr(scripting, "attached_component_ids", lambda *args: {other.id})
    t = tab(ss, 2)
    click(t, "Preview rotation")
    assert overlays(ss)[-1] is not None
    other.contentLocked = False
    click(t, "Rotate")
    assert len(ss.commits) == 1 and other.transform is None
    assert layer.nodes()[0].y != 0
    assert ss.pkg.log.count(("changed",)) == 1


def test_rotate_when_selected_owner_locked_in_bold_then_edit_regular_only(ss):
    ss.pkg.layer("A", "Bold").shapes[0].contentLocked = True
    t = tab(ss, 2)
    t.all_masters.setChecked(True)
    click(t, "Preview rotation")
    assert "1 proposed change across 1 layer." in ss.studio.status
    click(t, "Rotate")
    assert ss.commits == [("Transform Studio: rotate A", [("A", "Regular")], ["A"])]
    assert "A (Bold): locked shape" in ss.studio.status


def test_rotate_when_owner_locked_after_preview_then_no_history(ss):
    t = tab(ss, 2)
    click(t, "Preview rotation")
    ss.pkg.layer("A").shapes[0].contentLocked = True
    click(t, "Rotate")
    assert not ss.commits and not ss.pkg.writes()


def test_rotate_tab_when_presets_and_reflections_then_selection_moves(ss):
    t = tab(ss, 2)
    replace_text(t.glyphs_field, "A")
    assert t.targets.original is None
    click(t, "Preview rotation")
    assert ss.commits == [] and overlays(ss)[-1] is not None
    click(t, "Rotate")
    assert ss.commits[-1] == ("Transform Studio: rotate A", [("A", "Regular")], ["A"])
    click(t, "45° CW")
    assert ss.commits[-1][0] == "Transform Studio: rotate A"
    click(t, "Preview horizontal reflection")
    click(t, "Reflect horizontal")
    assert ss.commits[-1][0] == "Transform Studio: reflect horizontal A"
    assert ss.studio.status == "Reflected the selection horizontally on 1 layer in 1 glyph."
    click(t, "Reflect vertical")
    assert ss.commits[-1][0] == "Transform Studio: reflect vertical A"
    assert not t.allow_bases.isVisibleTo(t.widget)


def test_tabs_when_master_row_selection_and_hints_then_follow(ss):
    t = tab(ss, 0)
    replace_text(t.glyphs_field, "A")
    assert t.targets.original is None
    t.master_input.set_current("Bold")
    assert ss.studio.master == "Bold" and ("load", "A", "Bold") in ss.preview.calls
    t.row_chosen("O", "Regular")
    assert ss.studio.master == "Regular"
    t.row_chosen("")
    ss.studio._selection = list
    assert t.use_selection() == []
    ss.studio._selection = lambda: ["H"]
    click(t, "Use font selection")
    assert t.glyphs_field.text() == "H"
    ss.studio._commit = lambda label, layers, glyphs, mutate, read_back: mutate()
    click(t, "Remove PostScript hints")
    assert "Removed PostScript hints from 1 layer." in ss.shell.status.text()
    replace_text(t.glyphs_field, "")
    click(t, "Preview transform")
    assert ss.shell.status.text().startswith(f"{APP_LABEL}: ")


def test_records_when_no_change_then_note_row():
    session, tabs = _session(), importlib.import_module(TABS)
    rows = [
        session.Row("A", "Regular", None, (), ""),
        session.Row("O", "Bold", None, (), "auto layer, skipped"),
    ]
    assert tabs.records(rows) == [("A", "Regular", ("Regular", "", "", "", "no change")),
                                  ("O", "Bold", ("Bold", "", "", "", "auto layer, skipped"))]  # fmt: skip


def test_show_when_build_fails_then_shell_closed(studio_qt, monkeypatch):  # noqa: F811
    import fontlabapp.fontui as fontui

    closed = []
    real = fontui.app_shell

    def failing(*args, **kwargs):
        shell = real(*args, **kwargs)
        studio_qt.owned.append(shell)
        shell.add_tab = lambda spec: (_ for _ in ()).throw(RuntimeError("boom"))
        original = shell.close
        shell.close = lambda: (closed.append(True), original())
        return shell

    monkeypatch.setattr(fontui, "app_shell", failing)
    studios = importlib.import_module(PKG)
    with pytest.raises(RuntimeError, match="boom"):
        studios.show(
            package=lambda: None, font=lambda: None, preview=lambda shell, studio: None
        )
    assert closed == [True]


def test_glyph_preview_when_font_then_control_less_tglyph(monkeypatch):
    import fontlabapp.fontui as fontui

    app = importlib.import_module(f"{PKG}.app")
    seen = []
    monkeypatch.setattr(
        fontui, "glyph_view", lambda *a, **k: seen.append((a, k)) or "view"
    )
    shell = SimpleNamespace(widget="w", hint_check="hc")
    assert (
        app._glyph_preview(shell, SimpleNamespace(font=lambda: None, current="Regular"))
        is None
    )
    assert (
        app._glyph_preview(
            shell, SimpleNamespace(font=lambda: "font", current="Regular")
        )
        == "view"
    )
    assert seen == [(("font", "w"), {"layer": "Regular", "controls": False, "label_prefix": APP_LABEL,
                                     "hint_check": "hc"})]  # fmt: skip


def test_registry_when_imported_then_three_tabs_registered_once():
    studios = importlib.import_module("fontlabapp.studios")
    importlib.import_module(PKG)
    assert [spec.title for spec in studios.tabs(APP_LABEL)] == [
        "Transform",
        "Slant",
        "Rotate & reflect",
    ]
    importlib.reload(sys.modules[PKG])
    assert len(studios.tabs(APP_LABEL)) == 3


def test_shell_status_when_status_text_is_property_or_method_then_string(studio_qt):  # noqa: F811
    from types import SimpleNamespace as NS

    from fontlabapp.studios.transform_studio.session import Studio

    own = NS(status="own", shell=NS())
    prop = NS(
        status="own", shell=NS(status=NS(text="Shell text"))
    )  # PythonQt: str property
    call = NS(
        status="own", shell=NS(status=NS(text=lambda: "Shell text"))
    )  # PySide: method
    bare = NS(status="own", shell=NS(status=None))
    assert Studio.shell_status(prop) == Studio.shell_status(call) == "Shell text"
    assert Studio.shell_status(bare) == Studio.shell_status(own) == "own"


def test_tabs_when_opened_then_selection_and_help_on_every_page(ss):
    from fontlabapp.qt.help import missing_help

    for page in range(ss.shell.tabs.count()):
        ss.shell.tabs.setCurrentIndex(page)
        assert missing_help(ss.shell.widget) == []
    for view in ss.studio.views:
        assert view.__self__.glyphs_field.text() == "A"
    first = tab(ss, 0)
    replace_text(first.glyphs_field, "O")
    ss.studio.reload()
    assert first.names() == ["O"]


def test_base_opt_in_warns_about_undo(ss):
    assert "Undo cannot restore their previous anchors and locks" in tab(ss, 0).allow_bases.statusTip()


def test_hinted_opt_in_distinguishes_editing_from_removal(ss):
    help_text = tab(ss, 0).allow_hinted.statusTip()
    assert "PostScript" in help_text and "TrueType" in help_text
    assert "without removing" in help_text


def linked_glyph(pkg):
    pkg.add(
        "B",
        lambda log: (
            [
                NShape([square(log, x0=268)], log=log),
                NShape(component=True, box=(300, 0, 10, 10), log=log),
            ],
            [("bottom", 310, 0)],
        ),
    )
    layer = pkg.layer("B")
    layer.metricsLeft = "=H"
    return layer


@pytest.mark.parametrize(("chosen", "kept"), [(["B", "H"], "H"), (["C", "H"], "H"), (["C", "B"], "B"), (["B"], "")])
def test_transform_when_base_is_selected_too_then_composite_is_not_transformed_twice(chosen, kept):
    """A composite follows its base, also through a second composite (C uses B, B uses H)."""
    s = studio()
    linked_glyph(s.shell.pkg)
    s.shell.pkg.add("C", lambda log: [NShape(component=True, box=(0, 0, 10, 10), log=log, base="B")])
    row = s.plan(scale(_model(), 90), chosen, whole_layer=True, allow_hinted=True)[0]
    if kept:
        assert not row.steps and row.note == f"uses {kept}, which is also selected, kept"
    else:
        assert row.steps and not row.note


def test_transform_when_selected_base_is_skipped_then_composite_is_transformed():
    """A hinted H stays as it is, so B does not follow it and C follows only B."""
    s = studio()
    linked_glyph(s.shell.pkg)
    s.shell.pkg.add("C", lambda log: [NShape(component=True, box=(0, 0, 10, 10), log=log, base="B")])
    found = {row.glyph: row for row in s.plan(scale(_model(), 90), ["C", "B", "H"], whole_layer=True)}
    assert found["H"].note and not found["H"]._executable
    assert found["B"].steps and not found["B"].note
    assert not found["C"].steps and found["C"].note == "uses B, which is also selected, kept"


def test_transform_when_components_form_a_loop_then_all_are_kept():
    s = studio()
    for name, base in (("P", "Q"), ("Q", "R"), ("R", "P")):
        s.shell.pkg.add(name, lambda log, base=base: [NShape(component=True, box=(0, 0, 10, 10), log=log, base=base)])
    found = s.plan(scale(_model(), 90), ["P", "Q", "R"], whole_layer=True)
    assert [bool(row.steps) for row in found] == [False] * 3
    assert all(row.note.endswith("which is also selected, kept") for row in found)


def test_transform_when_component_locked_in_one_master_then_only_that_layer_is_kept(qt_transform):
    s = studio()
    linked_glyph(s.shell.pkg)
    qt_transform.stored.locked.add(("B", "Bold", "H"))
    found = {row.master: row for row in s.plan(scale(_model(), 90), ["B"], masters=["Regular", "Bold"], whole_layer=True)}
    assert found["Regular"].steps and not found["Regular"].note
    assert not found["Bold"].steps and found["Bold"].note == "locked component, kept"
    assert qt_transform.stored.calls == ["B"], "one export serves every master"


@pytest.mark.parametrize("fault", ["unreadable", "mismatched"])
def test_transform_when_component_data_is_unknown_then_glyph_is_kept(qt_transform, fault):
    s = studio()
    linked_glyph(s.shell.pkg)
    getattr(qt_transform.stored, fault).add("B")
    row = s.plan(scale(_model(), 90), ["B"], whole_layer=True)[0]
    assert not row.steps and row.note == "component data could not be read, kept"


def test_composite_note_when_layer_is_a_background_view_then_unknown():
    """The export describes the foreground, so it says nothing about a background."""
    from fontlabapp.core import scripting

    pkg = studio().shell.pkg
    layer = linked_glyph(pkg)
    object.__setattr__(layer, "isGeometryView", True)
    note = scripting._composite_note(pkg, pkg.findName("B"), layer)
    assert note == "component data could not be read, kept"


def test_transform_when_locked_after_preview_then_apply_writes_nothing(qt_transform):
    s = studio()
    linked_glyph(s.shell.pkg)
    assert s.plan(scale(_model(), 90), ["B"], whole_layer=True)[0].steps
    qt_transform.stored.locked.add(("B", "Regular", "H"))
    s.shell.pkg.log.clear()
    assert not s.apply("transform", scale(_model(), 90), ["B"], whole_layer=True)
    assert not [entry for entry in s.shell.pkg.log if entry[0] in ("node", "bake", "shape changed")]


def test_transform_when_glyph_has_no_components_then_no_export(qt_transform):
    s = studio()
    assert s.plan(scale(_model(), 90), ["A", "O"], whole_layer=True)[0].steps
    assert qt_transform.stored.calls == []


def selected_composite(pkg, *, base_selected):
    """X uses the unhinted A and is selected; A has a selected contour or nothing."""
    pkg.add("X", lambda log: [NShape(component=True, box=(0, 0, 10, 10), log=log, base="A", selected=True)])
    if not base_selected:
        for layer in pkg.glyphs["A"]._layers.values():
            for node in layer.nodes():
                object.__setattr__(node, "selected", False)


def rotate(name, master, snap):
    return _model().selection_plan(snap, _model().rotation_linear(90))


@pytest.mark.parametrize("base_selected", [True, False])
def test_rotate_when_component_and_base_are_selected_then_only_the_base_turns(base_selected):
    s = studio()
    selected_composite(s.shell.pkg, base_selected=base_selected)
    found = {row.glyph: row for row in s.plan(rotate, ["X", "A"], selected_components=True)}
    assert bool(found["A"].steps) is base_selected
    assert bool(found["X"].steps) is not base_selected
    notes = [note for *_, note in found["X"].attached]
    assert notes == (["uses A, which is also selected, kept"] if base_selected else [])


def test_kept_components_when_base_is_a_mark_then_listed_with_attached(qt_transform):
    from fontlabapp.core import scripting

    s = studio()
    pkg = s.shell.pkg
    pkg.add("ringcomb", lambda log: ([NShape([square(log)], log=log)], [("_top", 50, 90)]))
    pkg.add("nested", lambda log: [NShape(component=True, box=(0, 0, 10, 10), log=log, base="ringcomb")])
    bases = ("ringcomb", "H", "O", "nested")
    pkg.add("X", lambda log: [NShape(component=True, box=(0, 0, 10, 10), log=log, base=b) for b in bases])
    layer = pkg.layer("X")
    for number, shape in enumerate(layer.shapes, 1):
        shape.id = number
    qt_transform.stored.attached.add(("X", "Regular", "O"))
    mark = "uses the mark ringcomb, which FontLab places by anchors, kept"
    assert scripting._kept_components(pkg, pkg.findName("X"), layer, layer.shapes) == {
        1: mark,
        3: "Attached by anchors: move the anchor instead.",
        4: mark,
    }


@pytest.mark.parametrize(("matrix", "problems"), [((0, 1, -1, 0, 51, 20), 0), ((0, 1, -1, 0, 52, 20), 1), ((0, 1, -0.9, 0, 51, 20), 1)])
def test_verify_when_fontlab_rounds_component_offset_then_only_rounding_passes(matrix, problems):
    g = _geo()
    want = g.Layer(shapes=(g.Shape(matrix=(0, 1, -1, 0, 50.6, 20.3), component=True),))
    got = g.Layer(shapes=(g.Shape(matrix=matrix, component=True),))
    assert len(g.verify("A", want, got, [("shape", 0, want.shapes[0].matrix, False)])) == problems


@pytest.mark.parametrize(("stored", "problems"), [(61, 0), (62, 1)])
def test_verify_when_link_moves_a_rounded_component_offset_then_only_rounding_passes(stored, problems):
    """Planned 50.6, moved by 10 by the link, stored as 61."""
    from PySide6.QtGui import QTransform

    s = studio()
    layer = linked_glyph(s.shell.pkg)
    native, g = importlib.import_module(f"{PKG}.native"), _geo()
    whole = NShape(component=True, box=(0, 0, 10, 10), transform=QTransform.fromTranslate(20, 0), log=s.shell.pkg.log)
    layer.shapes.append(whole)
    snap = native.snapshot(layer)
    part = snap.shapes[1]._replace(matrix=(1, 0, 0, 1, 50.6, 0))
    want = snap._replace(shapes=(snap.shapes[0], part, snap.shapes[2]))
    for node in layer.nodes():
        node.x += 10
    layer.anchors[0].point._x += 10
    layer.shapes[1].transform = QTransform.fromTranslate(stored, 0)
    whole.transform = QTransform.fromTranslate(30, 0)
    steps = [("shape", 1, part.matrix, False)]
    assert len(g.verify("B", want, native.snapshot(layer), steps)) == problems


def test_plan_when_tool_edits_only_nodes_then_composite_rule_does_not_apply():
    """Nudge and Simplify share plan() and edit the glyph's own nodes only."""
    s = studio()
    linked_glyph(s.shell.pkg)
    assert s.plan(scale(_model(), 90), ["B", "H"])[0].steps


def test_transform_when_component_is_a_mark_then_composite_is_kept():
    """FontLab 9.2 re-places mark components, and its Undo does not restore them."""
    s = studio()
    s.shell.pkg.add("ringcomb", lambda log: ([NShape([square(log)], log=log)], [("_top", 50, 90)]))
    s.shell.pkg.add("ring", lambda log: [NShape(component=True, box=(0, 0, 10, 10), log=log, base="ringcomb")])
    row = s.plan(scale(_model(), 90), ["ring"], whole_layer=True)[0]
    assert not row.steps and row.note == "uses the mark ringcomb, which FontLab places by anchors, kept"


@pytest.mark.parametrize("action", ["transform", "slant"])
def test_apply_when_link_repositions_whole_layer_then_success(action):
    s = studio()
    layer = linked_glyph(s.shell.pkg)

    def slant(name, master, snap):
        return _model().slant_changes(snap, 10, 50, True)

    planner = scale(_model(), 90) if action == "transform" else slant
    assert s.apply(action, planner, ["B"]), s.status
    assert min(n.x for n in layer.nodes()) == pytest.approx(268)
    assert layer.advanceWidth > 500
    assert s.status.endswith("B keeps its linked sidebearings (=H).")


@pytest.mark.parametrize(
    "fault", ["node", "vertical", "unlinked", "changed_side", "anchor", "component"]
)
def test_apply_when_shift_not_explained_by_link_then_failure(fault):
    s = studio()
    layer = linked_glyph(s.shell.pkg)
    update = layer.update
    if fault == "unlinked":
        layer.metricsLeft = ""

    def faulty_update():
        layer.metricsLeft = "=H"
        update()
        if fault == "unlinked":
            layer.metricsLeft = ""
        elif fault == "changed_side":
            layer.metricsLeft, layer.metricsRight = "", "=H"
        elif fault == "node":
            layer.nodes()[1].x += 2
        elif fault == "vertical":
            layer.nodes()[0].y += 3
        elif fault == "anchor":
            layer.anchors[0].point._x -= 2
        else:
            layer.shapes[1].transform.translate(3, 0)

    layer.update = faulty_update
    assert not s.apply("transform", scale(_model(), 90), ["B"])
    assert "Partly applied" in s.status and "Undo" in s.status


def test_transform_when_both_axes_round_to_origin_then_refuse_before_history():
    s = studio()
    layer = linked_glyph(s.shell.pkg)

    def move(name, master, snap):
        return _geo().transform_changes(
            snap, _geo().translate(-309.6, 0.4), True, "Move"
        )

    assert not s.apply("transform", move, ["B"])
    assert "0, 0" in s.status and not s.shell.calls
    assert layer.anchors[0].point.x() == 310


@pytest.mark.parametrize("at_origin", [False, True])
def test_transform_when_link_settles_pin_at_origin_then_warn_only_on_move(at_origin):
    s = studio()
    layer = linked_glyph(s.shell.pkg)
    layer.anchors[0].point._x = 0 if at_origin else 20

    def move(name, master, snap):
        return _geo().transform_changes(
            snap, _geo().translate(20, 0), at_origin, "Move"
        )

    assert s.apply("transform", move, ["B"]) == at_origin, s.status
    assert layer.anchors[0].point.x() == 0
    if not at_origin:
        assert "0, 0" in s.status and "Undo" in s.status


def test_preview_and_result_when_multiple_links_then_one_note_and_tooltip(ss):
    linked_glyph(ss.pkg)
    ss.pkg.layer("A").metricsRight = "=H"
    t = tab(ss, 0)
    replace_text(t.glyphs_field, "B A")
    t.move_y.setValue(20)
    click(t, "Preview transform")
    assert "Linked sidebearings" not in ss.shell.status.text()
    t.scale_x.setValue(90)
    click(t, "Preview transform")
    assert ss.shell.status.text().endswith(
        "Linked sidebearings stay as they are: B, A."
    )
    click(t, "Transform")
    assert ss.shell.status.text().endswith("2 glyphs keep their linked sidebearings.")
    assert "B, A" in ss.shell.status.toolTip()
    click(t, "Preview transform")
    assert not ss.shell.status.toolTip()


def test_rotate_when_empty_selection_then_explain_what_to_select(ss):
    t = tab(ss, 2)
    for node in ss.pkg.layer("A").nodes():
        node.selected = False
    for button in ("Preview rotation", "Rotate"):
        click(t, button)
        assert "Select nodes in the Glyph window first." in ss.shell.status.text()
    ss.pkg.layer("A").nodes()[0].selected = True
    click(t, "Rotate")
    assert "centre" in ss.shell.status.text()
    t.angle.setValue(0)
    click(t, "Rotate")
    assert "angle" in ss.shell.status.text()
    assert ss.commits == []


def test_smart_slant_when_only_advance_follows_link_then_success():
    s = studio()
    layer = s.shell.pkg.layer("A")
    layer.metricsWidth = "=H"
    layer.update = lambda: setattr(layer, "advanceWidth", 500)

    def slant(name, master, snap):
        return _model().smart_changes(snap, 10, True, True)

    assert s.apply("smart slant", slant, ["A"]), s.status
    assert any(step[0] == "advance" for step in s.rows[0].steps)
    assert layer.advanceWidth == 500
    assert s.status.endswith("A keeps its linked sidebearings (=H).")


@pytest.mark.parametrize(
    "change", ["selection", "layer", "component", "source", "base", "unchanged"]
)
def test_rotation_only_writes_reviewed_selection(change, monkeypatch):
    from fontlabapp.core import scripting

    s = studio()
    model = _model()
    layer = s.shell.pkg.layer("A")
    layer.id = 41
    if change in {"component", "source", "base"}:
        shape = NShape(
            component=True, selected=True, box=(0, 0, 10, 10), log=s.shell.pkg.log
        )
        shape.id = 23
        shape.shapeData.componentGlyph = "acute"
        shape.shapeData.componentLayer = "Regular"
        layer.shapes.append(shape)
        monkeypatch.setattr(scripting, "attached_component_ids", lambda *args: set())

    def rotate(name, master, snap):
        return model.selection_plan(snap, model.rotation_linear(90))

    s.plan(rotate, ["A"], selected_components=True)
    old = s.attachments()
    if change == "selection":
        for i, node in enumerate(layer.nodes()):
            node.selected = i > 1
    elif change == "layer":
        layer.id += 1
    elif change == "component":
        shape.id += 1
    elif change == "source":
        shape.shapeData.componentLayer = "Bold"
    elif change == "base":
        shape.shapeData.componentGlyph = "grave"
    ok = s.apply(
        "rotate", rotate, ["A"], selected_components=True, preview_attachments=old
    )
    assert ok == (change == "unchanged")
    assert len(s.shell.calls) == int(change == "unchanged")


def test_attached_mark_row_names_base_and_occurrence(ss, monkeypatch):
    from fontlabapp.core import scripting

    mark = NShape(component=True, selected=True, box=(0, 0, 10, 10), log=ss.pkg.log)
    mark.id = 21
    mark.shapeData.componentGlyph = "acutecomb"
    ss.pkg.layer("A").shapes.append(mark)
    monkeypatch.setattr(scripting, "attached_component_ids", lambda *args: {21})
    t = tab(ss, 2)
    click(t, "Preview rotation")
    assert t.records[0][2][1] == "acutecomb (component 1)"


def test_rotate_rechecks_preview_scope_and_angle_but_preset_is_immediate(ss):
    t = tab(ss, 2)
    click(t, "Preview rotation")
    t.all_masters.setChecked(True)
    click(t, "Rotate")
    assert not ss.commits
    click(t, "Preview rotation")
    t.angle.setValue(42)
    click(t, "Rotate")
    assert not ss.commits
    click(t, "45° CW")
    assert len(ss.commits) == 1


def test_rotation_refuses_new_master_after_all_master_preview(ss):
    t = tab(ss, 2)
    t.all_masters.setChecked(True)
    click(t, "Preview rotation")
    ss.pkg.masters = [*ss.pkg.masters, "Black"]
    click(t, "Rotate")
    assert not ss.commits
