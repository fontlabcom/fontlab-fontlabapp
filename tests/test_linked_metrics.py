# this_file: tests/test_linked_metrics.py
"""A metrics link can translate a layer but cannot distort it."""

import math
from types import SimpleNamespace as NS

import pytest

from _contour_fakes import NContour, NLayer, NNode, NShape, Point, square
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


def linked_component(dx, dy):
    """A linked layer with one square and one component, and its captured plan."""
    shapes = [NShape([square([])]), NShape(component=True, transform=T(dx=dx, dy=dy))]
    layer = NLayer("B", "Regular", shapes, log=[])
    layer.metricsLeft = "=H"
    return layer, links.capture(layer)


def store(layer, component):
    """The link moved the square by 10; the component is stored as given."""
    for node in layer.nodes():
        node.x += 10
    layer.shapes[1].transform = component


@pytest.mark.parametrize(
    ("want", "got", "fits"),
    [
        ((50.6, 0), (61, 0), True),  # 60.6 stored as 61
        ((50.6, 0.4), (61, 0), True),
        ((50.6, 0), (62, 0), False),
        ((50.6, 0), (60.7, 0), False),  # not a whole number: FontLab did not round it
        ((50, 0), (61, 0), False),
        ((50.6, 0), (61, 1), False),
    ],
)
def test_shift_when_fractional_component_offset_is_rounded_then_only_rounding_passes(want, got, fits):
    """The square moved by 10, so the offset is checked against 60.6."""
    layer, before = linked_component(*want)
    store(layer, T(dx=got[0], dy=got[1]))
    if fits:
        assert links.shift(before, layer, 1e-6) == pytest.approx(10)
    else:
        with pytest.raises(ValueError):
            links.shift(before, layer, 1e-6)


@pytest.mark.parametrize(("stored", "fits"), [(60, False), (61, True), (62, False)])
def test_shift_when_whole_nodes_show_the_shift_then_component_may_only_round(stored, fits):
    """The nodes moved by exactly 10, so 50.6 can only be stored as 61 (0.5 unit tolerance)."""
    layer, before = linked_component(50.6, 0)
    store(layer, T(dx=stored))
    if fits:
        assert links.shift(before, layer) == 10
    else:
        with pytest.raises(ValueError):
            links.shift(before, layer)


def test_shift_when_link_moves_by_a_fraction_then_whole_nodes_do_not_rule_out_the_others():
    """A shift of 10.4 stores whole nodes 10 higher and 5.3 as 16."""
    layer = NLayer("B", "Regular", [NShape([square([])])], log=[])
    layer.metricsLeft = "=H"
    layer.nodes()[0].x = 5.3
    before = links.capture(layer)
    for node in layer.nodes():
        node.x = math.floor(node.x + 10.4 + 0.5)
    assert 10 < links.shift(before, layer) < 11


def test_shift_when_component_matrix_changes_then_no_rounding_is_allowed():
    layer, before = linked_component(50.6, 0)
    store(layer, T(dx=61, m11=0.9))
    with pytest.raises(ValueError):
        links.shift(before, layer, 1e-6)


@pytest.mark.parametrize(("stored", "fits"), [(61, True), (62, False)])
def test_check_moves_when_link_rounds_component_offset_then_accepted(stored, fits):
    from fontlabapp.studios import _contours

    layer, _ = linked_component(0, 0)
    component, whole = layer.shapes[1], NShape(component=True, transform=T(dx=20))
    layer.shapes.append(whole)
    moves = _contours._SelectionMoves()
    placed = [(component, (1, 0, 0, 1, 50.6, 0))]
    moves.expected = links.planned(layer, moves, placed)
    store(layer, T(dx=stored))
    whole.transform = T(dx=30)
    if fits:
        _contours.check_moves(layer, moves, placed)
    else:
        with pytest.raises(RuntimeError, match="Undo"):
            _contours.check_moves(layer, moves, placed)


def composite_of_linked_base(*, linked=False):
    """eogonek: an ogonek outline and the component e, whose left side follows o (Issue 280, T57)."""
    base = NLayer("e", "Regular", [NShape([square([], x0=100)])], log=[])
    base.metricsLeft = "=o"
    shapes = [NShape([square([])]), NShape(component=True, base="e", transform=T(dx=20, m21=0.2))]
    layer = NLayer("eogonek", "Regular", shapes, log=[])
    if linked:
        layer.metricsLeft = "e"
    package = NS(findName=lambda name: NS(layers=[base]) if name == "e" else None)
    object.__setattr__(layer, "glyph", NS(package=package))
    return layer, base


def follow_link(layer, base, offset, *, base_moves=-7, layer_moves=0):
    for node in base.nodes():
        node.x += base_moves
    for node in layer.nodes():
        node.x += layer_moves
    layer.shapes[1].transform = T(dx=offset, m21=0.2)


@pytest.mark.parametrize(
    ("offset", "base_moves", "layer_moves", "fits"),
    [
        (27, -7, 0, True),  # the opposite of the base
        (26, -7, 0, True),  # FontLab rounds base and component separately
        (28, -7, 0, True),
        (29, -7, 0, False),
        (20, -7, 0, False),  # the drawing moved with the base
        (27, 0, 0, False),  # no base moved
        (27, -7, 3, False),  # the outline of a layer without links moved
    ],
)
def test_follows_when_link_moves_the_base_then_only_the_opposite_shift_passes(offset, base_moves, layer_moves, fits):
    layer, base = composite_of_linked_base()
    before, bases = links.planned(layer, (), unlinked=True), links.linked_bases(layer, {})
    follow_link(layer, base, offset, base_moves=base_moves, layer_moves=layer_moves)
    assert links.follows(before, layer, bases) is fits


@pytest.mark.parametrize(("offset", "fits"), [(37, True), (40, False)])
def test_shift_when_linked_composite_has_a_moved_base_then_both_shifts_count(offset, fits):
    layer, base = composite_of_linked_base(linked=True)
    before, bases = links.capture(layer), links.linked_bases(layer, {})
    follow_link(layer, base, offset, layer_moves=10)
    if fits:
        assert links.shift(before, layer, bases=bases) == pytest.approx(10)
    else:
        with pytest.raises(ValueError):
            links.shift(before, layer, bases=bases)


@pytest.mark.parametrize("loop", [False, True])
def test_follows_when_the_linked_base_is_itself_a_composite_of_a_moved_base(loop):
    """c follows o; cent holds c and is linked to it; the edited glyph holds cent."""
    c = NLayer("c", "Regular", [NShape([square([])])], log=[])
    parts = [NShape([square([])]), NShape(component=True, base="c", transform=T(dx=0))]
    cent = NLayer("cent", "Regular", parts, log=[])
    layer = NLayer("x", "Regular", [NShape(component=True, base="cent", transform=T(dx=20))], log=[])
    c.metricsLeft, cent.metricsLeft = "=o", "c"
    if loop:
        c.shapes.append(NShape(component=True, base="cent", transform=T(dx=0)))
    layers = {"c": c, "cent": cent}
    package = NS(findName=lambda name: NS(layers=[layers[name]]))
    for item in (c, cent, layer):
        object.__setattr__(item, "glyph", NS(package=package))
    before, bases = links.planned(layer, (), unlinked=True), links.linked_bases(layer, {})
    if loop:  # FontLab has no such glyph; the walk must end at the second cent
        assert bases == ((cent, links.capture(cent), ((c, links.capture(c), ()),)),)
        assert links.follows(before, layer, bases)
        return
    for node in (*c.nodes(), *cent.nodes()):
        node.x -= 7
    layer.shapes[0].transform = T(dx=27)  # the c in cent moved by its link and back
    assert links.follows(before, layer, bases)


def test_linked_bases_when_layers_share_a_base_then_it_is_read_once(monkeypatch):
    layer, base = composite_of_linked_base()
    read = []
    capture = links.capture
    monkeypatch.setattr(links, "capture", lambda item: read.append(item) or capture(item))
    cache = {}
    first, second = links.linked_bases(layer, cache), links.linked_bases(layer, cache)
    assert first == second and first[0][0] is base
    assert read == [base]


def test_shift_when_width_link_moves_whole_nodes_then_fractional_advance_is_accepted():
    layer = NLayer("a", "Regular", [NShape([square([])])], log=[])
    layer.metricsWidth = "=b"
    before = links.capture(layer)
    for node in layer.nodes():
        node.x += 5
    layer.advanceWidth += 4.6
    assert links.shift(before, layer) == pytest.approx(4.6)


def test_linked_bases_when_no_base_is_linked_then_empty():
    layer, base = composite_of_linked_base()
    base.metricsLeft = ""
    assert links.linked_bases(layer, {}) == ()


@pytest.mark.parametrize(("offset", "problems"), [(27, []), (35, ["Regular: a shape"])])
def test_write_checks_when_link_moves_the_base_of_an_edited_composite(offset, problems):
    from fontlabapp.contours.transform.model import TransformEditor
    from fontlabapp.masters.layers.writer import write_checks

    layer, base = composite_of_linked_base()
    object.__setattr__(layer, "changed", lambda: None)
    editor = TransformEditor()
    editor.write = lambda *args: None  # the shape already has the planned matrix
    steps = [("shapes", [(layer.shapes[1], (1, 0, 0.2, 1, 20, 0), False, None)])]
    mutate, read_back = write_checks(editor, [(layer, steps)])
    mutate()
    follow_link(layer, base, offset)
    assert read_back() == problems


@pytest.mark.parametrize(("offset", "ok"), [(27, True), (35, False)])
def test_transform_studio_verify_when_link_moves_the_base_of_an_edited_composite(offset, ok):
    from fontlabapp.studios.transform_studio import geometry, native

    layer, base = composite_of_linked_base()
    plan, bases = native.snapshot(layer), links.linked_bases(layer, {})
    follow_link(layer, base, offset)
    steps = [("shape", 1, plan.shapes[1].matrix, False)]
    assert (not geometry.verify("eogonek", plan, native.snapshot(layer), steps, bases=bases)) is ok


def group_layer(selected=()):
    """Hbar: its own bar and a group whose contours FontLab copies from the shared elements of H."""
    log = []
    bar = NShape([square(log, y0=540)], log=log)
    group = NShape([square(log), square(log, x0=300, selected=selected)], log=log)
    group.includesList = [NShape([square(log)])]
    layer = NLayer("Hbar", "Regular", [bar, group], [("top", 16, 700)], log=log)
    layer.metricsLeft = "=H"
    return layer


def rebuild(shape):
    """FontLab copies the contours of a group again: equal values, new native ids, no selection."""
    copies = [
        NContour([NNode(n.x, n.y, n.on, n.smooth, log=shape.log) for n in contour.nodes()],
                 contour.closed, contour.isTT, log=shape.log)
        for contour in shape.contours
    ]  # fmt: skip
    shape.contours[:] = copies


@pytest.mark.parametrize("selected", [(), (1,)])
def test_shift_when_fontlab_rebuilds_a_group_then_new_native_ids_pass(selected):
    layer = group_layer(selected)
    before = links.capture(layer)
    ids = [n.id for n in layer.nodes()]
    rebuild(layer.shapes[1])
    assert ids[:4] == [n.id for n in layer.nodes()][:4] and not set(ids[4:]) & {n.id for n in layer.nodes()}
    assert links.shift(before, layer) == 0
    for node in layer.nodes():
        node.x += 7
    layer.anchors[0].point = Point(23, 700)
    assert links.shift(before, layer) == 7


@pytest.mark.parametrize("selected", [(), (1,)])
def test_transform_studio_verify_when_fontlab_rebuilds_a_group_then_accepted(selected):
    from fontlabapp.studios.transform_studio import geometry, native

    layer = group_layer(selected)
    plan = native.snapshot(layer)
    rebuild(layer.shapes[1])
    steps = [("shape", 1, plan.shapes[1].matrix, False)]
    assert geometry.verify("Hbar", plan, native.snapshot(layer), steps) == []
    layer.shapes[1].contours[1].nodes()[2].x += 3
    assert geometry.verify("Hbar", plan, native.snapshot(layer), steps)


def _drop_node(shape):
    shape.contours[1].removeAt(3)


def _swap_contours(shape):
    shape.contours[:] = list(shape.contours)[::-1]


def _node(key, value):
    return lambda shape: setattr(shape.contours[1].nodes()[2], key, value)


@pytest.mark.parametrize(
    "change",
    [
        _node("on", False),
        _node("smooth", True),
        _node("x", 403),
        _node("y", 97),
        _drop_node,
        _swap_contours,
        lambda shape: shape.contours.pop(),
        lambda shape: setattr(shape.contours[1], "closed", False),
        lambda shape: setattr(shape.contours[1], "isTT", True),
    ],
)
def test_shift_when_a_rebuilt_group_differs_then_refused(change):
    layer = group_layer()
    before = links.capture(layer)
    rebuild(layer.shapes[1])
    change(layer.shapes[1])
    with pytest.raises(ValueError):
        links.shift(before, layer)


def test_shift_when_elements_are_replaced_or_selection_of_an_own_outline_changes_then_refused():
    layer = group_layer()
    before = links.capture(layer)
    layer.shapes[0].contours[0].nodes()[0].selected = True
    with pytest.raises(ValueError, match="structure"):
        links.shift(before, layer)
    layer.shapes[0].contours[0].nodes()[0].selected = False
    layer.shapes[1:] = [NShape(layer.shapes[1].contours, log=[])]
    with pytest.raises(ValueError, match="structure"):
        links.shift(before, layer)


def test_shift_when_a_component_points_to_another_glyph_then_refused():
    layer = group_layer()
    layer.shapes.append(NShape(component=True, base="H"))
    before = links.capture(layer)
    layer.shapes[2].shapeData.componentGlyph = "I"
    with pytest.raises(ValueError, match="structure"):
        links.shift(before, layer)


def test_write_checks_when_fontlab_rebuilds_the_slanted_group_then_stored(monkeypatch):
    """Transform Studio > Slant on Hbar in FontLab 9.2.9835 (Issue 280, T57)."""
    from fontlabapp.contours.transform import model
    from fontlabapp.masters.layers.writer import write_checks

    monkeypatch.setattr(model, "_native", lambda name: NS(QtGui=NS(QTransform=lambda a, b, c, d, e, f: T(e, f, a, b, c, d))))
    layer = group_layer()
    bar = layer.shapes[0]
    bake = bar.applyTransform
    bar.applyTransform = lambda: (bake(), setattr(bar, "transform", T()))
    object.__setattr__(layer, "changed", lambda: rebuild(layer.shapes[1]))
    object.__setattr__(layer, "update", lambda: True)
    for shape in layer.shapes:
        shape.transform = T()
        for contour in shape.contours:
            contour.nodesCount = 4
    rows = model.transform_changes(layer, (1, 0, 0.2, 1, 0, 0), False, "slant")
    assert [step[2] for step in rows[0].edit[1]] == [True, False]  # FontLab never bakes a group
    mutate, read_back = write_checks(model.TransformEditor(), [(layer, [rows[0].edit])])
    mutate()
    assert read_back() == []
    layer.shapes[1].contours[1].nodes()[2].x += 3
    with pytest.raises(RuntimeError, match="Regular: A node or anchor differs"):
        read_back()


def test_shift_when_a_plain_outline_gets_new_ids_then_refused():
    """Only an element with includes is copied by FontLab; elsewhere a new ID is a replaced contour."""
    layer = group_layer()
    before = links.capture(layer)
    rebuild(layer.shapes[0])
    with pytest.raises(ValueError, match="structure"):
        links.shift(before, layer)
