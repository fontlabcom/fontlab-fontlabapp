# this_file: tests/test_linked_metrics.py
"""A metrics link can translate a layer but cannot distort it."""

from types import SimpleNamespace as NS

import pytest

from _contour_fakes import NLayer, NShape, Point, square
from _outline_fakes import T
from fontlabapp.core import linked_metrics as links


def test_planned_when_wrappers_change_then_match_node_and_component_ids():
    shape = NShape([square([])])
    node = shape.contours[0].nodes()[0]
    component = NShape(component=True)
    layer = NLayer("B", "Regular", [shape, component], log=[])
    layer.metricsLeft = "=H"
    matrix = (1, 0, 0, 1, 18, 30)
    plan = links.planned(layer, [(node, 3, 5, None)], [(component, matrix)])
    assert plan.points[0] == (3, 5)
    assert plan.components == (matrix,)
    with pytest.raises(ValueError, match="no longer belongs"):
        links.planned(layer, [(square([]).nodes()[0], 3, 5, None)])


@pytest.mark.parametrize("field", ["metricsLeft", "metricsRight"])
def test_shift_when_layer_is_linked_then_check_every_object(field):
    shape = NShape([square([])], transform=T(m11=2))
    component = NShape(component=True, transform=T(dx=10))
    layer = NLayer("B", "Regular", [shape, component], [("bottom", 16, 0)], log=[])
    setattr(layer, field, "=H")
    before = links.capture(layer)
    layer.advanceWidth += 10
    assert links.shift(before, layer) == 0
    for node in shape.contours[0].nodes():
        node.x += 5
    component.transform = T(dx=20)
    with pytest.raises(ValueError):
        links.shift(before, layer)
    layer.anchors[0].point = Point(26, 0)
    assert links.shift(before, layer) == 10
    component.transform = T(dx=20, m11=1.1)
    with pytest.raises(ValueError):
        links.shift(before, layer)
    component.transform = T(dx=20)
    layer.advanceWidth = float("nan")
    with pytest.raises(ValueError):
        links.shift(before, layer)


def test_shift_when_link_changes_side_then_reject_even_if_formula_is_unchanged():
    layer = NLayer("B", "Regular", [NShape([square([])])], log=[])
    layer.metricsLeft = "=H"
    before = links.capture(layer)
    layer.metricsLeft, layer.metricsRight = "", "=H"
    layer.advanceWidth += 10
    with pytest.raises(ValueError, match="metrics links changed"):
        links.shift(before, layer)


def test_notes_when_multiple_masters_then_show_unique_glyph_names():
    names = ["B", "E", "B"]
    assert links.preview(names) == "Linked sidebearings stay as they are: B, E."
    assert (
        links.result(dict.fromkeys(names, ("=H",)))
        == "2 glyphs keep their linked sidebearings."
    )
    tooltip = []
    links.tooltip(NS(setToolTip=tooltip.append), names)
    assert tooltip == ["B, E"]


def test_shift_when_points_round_in_opposite_directions_then_preserve_tolerance():
    shape = NShape([square([])])
    layer = NLayer("B", "Regular", [shape], log=[])
    layer.metricsRight = "=H"
    nodes = shape.contours[0].nodes()
    nodes[0].x += 0.4
    nodes[1].x -= 0.4
    before = links.capture(layer)
    for node in nodes:
        node.x = round(node.x) + 10
    assert links.shift(before, layer) == pytest.approx(10)
    nodes[2].x += 1
    with pytest.raises(ValueError):
        links.shift(before, layer)


def test_shift_when_fractional_offset_and_rounding_then_use_one_feasible_translation():
    shape = NShape([square([])])
    layer = NLayer("B", "Regular", [shape], log=[])
    layer.metricsLeft = "=H"
    before = links.capture(layer)
    nodes = shape.contours[0].nodes()
    for i, node in enumerate(nodes):
        node.x += 10.24 if i % 2 else 10.25
        node.y += 0.49
    assert links.shift(before, layer, radial=True) == pytest.approx(10.245)
    nodes[0].x += 0.6
    with pytest.raises(ValueError):
        links.shift(before, layer, radial=True)
    assert links.shift(before, layer) == pytest.approx(10.545)


def test_shift_when_fractional_points_are_rounded_before_and_after_the_move():
    """Live slant of B in AnekLatin: 1003.55 and 1454.24 are stored, moved by 172.45 and rounded again."""
    layer = NLayer(
        "B", "Regular", [], [("bottom", 1003.552, 0), ("top", 1454.244, 2556)], log=[]
    )
    layer.metricsLeft = "=H"
    before = links.capture(layer)
    layer.anchors[0].point, layer.anchors[1].point = Point(1176, 0), Point(1626, 2556)
    assert links.shift(before, layer) == pytest.approx(172.1, abs=0.5)
    layer.anchors[1].point = Point(1624, 2556)  # two units off is a real difference
    with pytest.raises(ValueError):
        links.shift(before, layer)


def test_shift_when_planned_points_are_whole_then_one_rounding_only():
    layer = NLayer("B", "Regular", [], [("a", 100, 0), ("b", 200, 0)], log=[])
    layer.metricsLeft = "=H"
    before = links.capture(layer)
    layer.anchors[0].point, layer.anchors[1].point = Point(150, 0), Point(251.2, 0)
    with pytest.raises(ValueError):
        links.shift(before, layer)


def test_shift_when_width_only_then_advance_may_change_but_geometry_must_stay():
    layer = NLayer("B", "Regular", [NShape(component=True, transform=T(dx=10))], log=[])
    layer.metricsWidth = "=H"
    before = links.capture(layer)
    layer.advanceWidth += 40
    assert links.shift(before, layer) == 0
    layer.shapes[0].transform = T(dx=50)
    with pytest.raises(ValueError):
        links.shift(before, layer)


@pytest.mark.parametrize("dx", [0.49, -0.49])
def test_shift_when_subunit_translation_then_allow_two_roundings(dx):
    x = 100 + dx
    component = NShape(component=True, transform=T(dx=0))
    layer = NLayer("B", "Regular", [component], [("top", x, 100)], log=[])
    layer.metricsLeft = "=H"
    before = links.capture(layer)
    component.transform = T(dx=dx)
    layer.anchors[0].point = Point(round(round(x) + dx), 100)
    assert links.shift(before, layer) == dx
    layer.anchors[0].point = Point(100 - (1 if dx > 0 else -1), 100)
    with pytest.raises(ValueError):
        links.shift(before, layer)


def test_shift_when_sole_anchor_rounds_then_use_verified_advance_delta():
    layer = NLayer("B", "Regular", [], [("top", 100.49, 100)], log=[])
    layer.metricsLeft = "=H"
    before = links.capture(layer)
    layer.advanceWidth += 10
    layer.anchors[0].point = Point(110, 100)
    assert links.shift(before, layer) == 10


def test_shift_when_width_link_then_common_shift_needs_matching_advance():
    layer = NLayer("B", "Regular", [], [("top", 20, 700), ("bottom", 30, 0)], log=[])
    layer.metricsWidth = "=H"
    before = links.capture(layer)
    layer.anchors[0].point = Point(50, 700)
    layer.anchors[1].point = Point(60, 0)
    with pytest.raises(ValueError):
        links.shift(before, layer)
    layer.advanceWidth += 30
    assert links.shift(before, layer) == 30
