# this_file: tests/test_angularizzle_native.py
"""Owned strict native doubles; no FontLab or upstream execution."""

from copy import deepcopy
from time import monotonic
from types import SimpleNamespace as NS

import pytest

from fontlabapp.contours.angularizzle.native import NativeAdapterError, NativeBackend
from fontlabapp.contours.angularizzle.session import Session


class Point:
    def __init__(self, x, y):
        self._x, self._y = x, y

    def x(self):
        return self._x

    def y(self):
        return self._y


class Transform:
    def __init__(self, dx=0, dy=0, scale=1, shear=0):
        self.tx, self.ty, self.scale = dx, dy, scale
        self.shear = shear

    def isAffine(self):
        return True

    def isInvertible(self):
        return self.scale != 0

    def inverted(self):
        return Transform(
            -self.tx / self.scale + self.shear * self.ty / self.scale**2,
            -self.ty / self.scale, 1 / self.scale, -self.shear / self.scale**2,
        )

    def map(self, p):
        return Point(
            p.x() * self.scale + self.shear * p.y() + self.tx,
            p.y() * self.scale + self.ty,
        )

    def m11(self):
        return self.scale

    def m12(self):
        return 0

    def m13(self):
        return 0

    def m21(self):
        return self.shear

    def m22(self):
        return self.scale

    def m23(self):
        return 0

    def m31(self):
        return self.tx

    def m32(self):
        return self.ty

    def m33(self):
        return 1


_serial = 100


def identity():
    global _serial
    _serial += 1
    return _serial


class Node:
    def __init__(self, point, *, nodeType):
        assert nodeType == "on"
        self.id, self.position = identity(), point
        self.nodeState, self.name = 1, ""


class Contour:
    def __init__(self, nodes, *, closed):
        self.id, self._nodes, self.closed, self.isTT = (
            identity(),
            list(nodes),
            closed,
            False,
        )

    def nodes(self):
        return tuple(self._nodes)

    def segments(self):
        pairs = list(zip(self._nodes, self._nodes[1:]))
        if self.closed and self._nodes:
            pairs.append((self._nodes[-1], self._nodes[0]))
        return [tuple(n.position for n in pair) for pair in pairs]


class Shape:
    _content_locked = False

    @property
    def contentLocked(self) -> bool:
        """FontLab reads True for every component, whatever was stored."""
        return self.isComponent or self._content_locked

    @contentLocked.setter
    def contentLocked(self, flag: bool) -> None:
        self._content_locked = flag

    def __init__(self, contours=(), component=False):
        self.id, self._contours = identity(), list(contours)
        self.isComponent = component
        self.isComposite = component
        self.shapeData = NS(
            id=identity(),
            note="note",
            name="group",
            builder=None,
            componentGlyph="base",
            componentLayer="Regular",
        )
        self.transform = Transform()
        self.active, self.selected = True, False
        self.opacity, self.excluded, self.contentLocked = 1.0, False, False
        self.pen, self.brush = "pen", "brush"
        self.fail_clone = False

    @property
    def contours(self):
        if self.isComponent:
            for contour in self._contours:
                contour.id = identity()
                for node in contour.nodes():
                    node.id = identity()
        return self._contours

    def clone(self):
        if self.fail_clone:
            raise RuntimeError("clone failed")
        result = deepcopy(self)
        result.id, result.shapeData.id = identity(), identity()
        result.shapeData.note = ""  # old native clone defect is deliberately simulated
        for c in result.contours:
            c.id = identity()
            for n in c.nodes():
                n.id = identity()
                n.nodeState &= ~0x3008
        return result

    def changed(self):
        return None

    def removeContour(self, contour):
        self.contours.remove(contour)

    def addContour(self, contour, check_duplicate):
        assert check_duplicate is True
        if len(contour.nodes()) < 3:
            return
        self.contours.append(contour)


class Layer:
    def __init__(self, name, shapes):
        self.id, self.name, self.shapes = identity(), name, list(shapes)
        self.mark, self.autoLayer = 0, False
        self.note, self.recipe, self.lib = "layer note", "", {"nested": [1, True]}
        self.advanceWidth, self.advanceHeight = 600.0, 0.0
        self.metricsLeft = self.metricsRight = self.metricsWidth = ""
        self.transform, self.guidelines, self.anchors = Transform(), [], []
        self.tthProgram, self.ttData = [], NS(hasHints=lambda: False)
        self.events, self.fail_insert, self.fail_update = [], 0, False

    def removeShape(self, shape):
        self.events.append(("remove", shape.id))
        self.shapes.remove(shape)

    def insertShape(self, index, shape):
        self.events.append(("insert", shape.id))
        if self.fail_insert:
            self.fail_insert -= 1
            raise RuntimeError("insert failed")
        self.shapes.insert(index, shape)
        return shape

    def checkInitHistoryState(self, index):
        self.events.append(("history", index))

    def changed(self):
        self.events.append(("changed",))

    def update(self):
        if self.fail_update:
            raise RuntimeError("update failed")
        if self.metricsLeft:
            dx = 268 - min(
                shape.transform.map(node.position).x()
                for shape in self.shapes
                for contour in shape.contours
                for node in contour.nodes()
            )
            for shape in self.shapes:
                shape.transform.tx += dx
            for pin in self.anchors:
                pin.point = Point(pin.point.x() + dx, pin.point.y())
            self.advanceWidth += dx
        return True


class Glyph:
    def __init__(self, name, layers):
        self.id, self.name, self.layers = identity(), name, layers
        self.lastModified, self.events = "old date", []
        self._history = 0

    def currentHistoryState(self):
        return self._history

    def findLayer(self, name):
        return next((l for l in self.layers if l.name == name), None)

    def checkInitHistoryState(self, index):
        self.events.append(("history", index))

    def changed(self):
        pass

    def update(self):
        return True


def square(x=0):
    return Contour(
        [
            Node(Point(x + a, b), nodeType="on")
            for a, b in [(0, 0), (200, 0), (200, 200), (0, 200)]
        ],
        closed=True,
    )


@pytest.fixture
def host():
    layer = Layer("Regular", [Shape([square()]), Shape(component=True)])
    glyph = Glyph("a", [layer])
    package = NS(id=10, fgId=20, master="Regular", masters=["Regular"])
    package.findName = lambda name: glyph if name == glyph.name else None
    workspace = NS(currentPackage=package, packages=lambda: [package])
    font = NS(id=20, glyphs=[NS(name="a")])
    events = []
    native = NS(
        flWorkspace=NS(instance=lambda: workspace),
        flPackage=lambda p: p,
        CurrentFont=lambda: font,
        flNode=lambda point, nodeType: Node(
            Point(round(point.x()), round(point.y())), nodeType=nodeType
        ),
        flContour=Contour,
        flShape=Shape,
        flItems=lambda: NS(notifyChangesApplied=lambda *args: events.append(args)),
        UpdateAll=lambda: events.append("update"),
    )
    qt = NS(
        QtCore=NS(QPointF=Point, QDateTime=NS(currentDateTimeUtc=lambda: "new date")),
        QtGui=NS(QTransform=lambda *m: Transform(m[6], m[7], m[0])),
    )
    occ = NS(package=package, glyph=glyph, layer=layer, block_id=1, index=0)
    selection = NS(context=(10, "Regular", "editor", 1), occurrences=(occ,))

    def provider(deadline):
        return NS(
            context=selection.context,
            occurrences=tuple(
                NS(
                    package=o.package,
                    glyph=o.glyph,
                    layer=o.layer,
                    block_id=o.block_id,
                    index=o.index,
                    package_id=o.package.id,
                    glyph_id=o.glyph.id,
                    layer_id=o.layer.id,
                )
                for o in selection.occurrences
            ),
        )

    backend = NativeBackend(
        provider=provider, native=lambda name: {"fontlab": native, "PythonQt": qt}[name]
    )
    return NS(
        layer=layer,
        glyph=glyph,
        package=package,
        workspace=workspace,
        font=font,
        native=native,
        qt=qt,
        selection=selection,
        occ=occ,
        events=events,
        backend=backend,
    )


def test_capture_process_repeat_cancel_preserves_components_raw_and_metadata(host):
    original = host.layer.shapes[0]
    original.contours[0].nodes()[0].nodeState |= 0x3008
    original.transform = Transform(10, 20, 2)
    component = host.layer.shapes[1]
    session = Session(host.backend)
    assert session.source.layers[0].paths[0].segments[0].points == (
        (10.0, 20.0),
        (410.0, 20.0),
    )
    assert session.process("80", True)
    first = session.current.copy()
    first_shape = host.layer.shapes[0]
    assert session.process("80", True) and session.current == first
    assert host.layer.shapes[0] is first_shape
    assert host.layer.shapes[1] is component and host.layer.mark == 280
    assert host.layer.shapes[0].shapeData.note == "note"
    assert session.cancel()
    restored = host.layer.shapes[0]
    assert restored.contours[0].nodes()[0].nodeState == 0x3009
    assert restored.shapeData.name == "group" and restored.transform.tx == 10
    assert host.layer.note == "layer note" and host.layer.lib == {"nested": [1, True]}
    assert host.layer.shapes[1] is component and host.layer.mark == 280
    assert len([e for e in host.events if e != "update"]) == 3


def test_rounded_preview_uses_stored_nodes_and_resamples_the_opening_outline(host):
    shape = host.layer.shapes[0]
    shape.transform = Transform(-10, 20, 2.5)
    shape.contours[0].nodes()[0].position = Point(0.5, -0.5)
    session = Session(host.backend)
    opening = session.source.layers[0]
    for step, count in (("90", 24), ("150", 16)):
        assert session.process(step, True)
        stored = host.layer.shapes[0].contours[0].nodes()
        preview = session.current[opening.key].paths[0].segments
        assert len(preview) == len(stored) == count
        assert [s.points[0] for s in preview] == [
            (n.position.x() * 2.5 - 10, n.position.y() * 2.5 + 20) for n in stored
        ]
    assert session.cancel()
    assert session.current[opening.key].paths == opening.paths
    point = host.layer.shapes[0].contours[0].nodes()[0].position
    assert (point.x(), point.y()) == (0.5, -0.5)


def test_cancel_restores_raw_nodes_even_when_last_preview_matches_opening_paths(host):
    host.layer.shapes[0].contours[0].nodes()[0].nodeState = 0x3009
    session = Session(host.backend)
    assert session.process("50", True) and session.process("250", True)
    assert session.cancel()
    assert host.layer.shapes[0].contours[0].nodes()[0].nodeState == 0x3009


def test_component_only_preview_changes_mark_despite_regenerated_ids(host):
    component = Shape([square()], component=True)
    host.layer.shapes = [component]
    session = Session(host.backend)
    assert session.process("80", True)
    assert not session.current[session.source.layers[0].key].paths
    assert host.layer.mark == 280 and host.layer.shapes == [component]
    assert session.cancel()


@pytest.mark.parametrize("linked", [False, True])
def test_component_coordinates_still_verified_after_publication(host, linked):
    component = Shape([square()], component=True)
    host.layer.shapes = [component]
    if linked:
        host.layer.metricsLeft = "=H"
    session = Session(host.backend)

    def corrupt():
        component.contours[0].nodes()[0].position = Point(0.125, 0)

    host.native.UpdateAll = corrupt
    with pytest.raises(NativeAdapterError, match="verification"):
        session.process("80", True)


@pytest.mark.parametrize("damage", ["position", "closed"])
def test_staging_rejects_excess_local_rounding_or_topology_changes(host, damage):
    host.layer.shapes[0].transform = Transform(scale=0.25)
    session = Session(host.backend)

    def corrupt(nodes, closed):
        if damage == "position":
            nodes[0].position = Point(0.501, 0)
        return Contour(nodes, closed=closed and damage != "closed")

    host.native.flContour = corrupt
    with pytest.raises(ValueError, match="staged geometry"):
        session.process("20", True)
    assert not host.layer.events


@pytest.mark.parametrize("damage", ["node id", "contour id", "position"])
def test_post_write_requires_exact_staged_outline(host, damage):
    session = Session(host.backend)

    def corrupt():
        contour = host.layer.shapes[0].contours[0]
        node = contour.nodes()[0]
        if damage == "node id":
            node.id = identity()
        elif damage == "contour id":
            contour.id = identity()
        else:
            node.position = Point(0.125, 0)

    host.native.UpdateAll = corrupt
    with pytest.raises(NativeAdapterError, match="verification"):
        session.process("80", True)


def test_native_capture_has_separate_selected_input_and_first_master_target(host):
    auxiliary = Layer("Other", [Shape([square(30)])])
    host.glyph.layers.append(auxiliary)
    host.occ.layer = auxiliary
    session = Session(host.backend)
    assert session.source.layers[0].key != session.source.inputs[0].key
    assert session.process("80", True)
    assert auxiliary.mark == 0
    assert (
        session.cancel()
        and host.layer.shapes[0].contours[0].nodes()[0].position.x() == 0
    )


@pytest.mark.parametrize("height,shear", [(1, 0), (12, 0), (150, 0), (150, 0.1)])
def test_rounding_cannot_collapse_a_closed_outline_before_history(host, height, shear):
    host.layer.shapes[0].transform = Transform(scale=3, shear=shear)
    contour = square()
    for node in contour.nodes():
        point = node.position
        y = 30 + height * point.y() / 200
        node.position = Point(30 + shear * y / 3 + point.x() / 200, y)
    host.occ.layer = Layer("Bold", [Shape([contour])])
    host.glyph.layers.append(host.occ.layer)
    session = Session(host.backend)
    with pytest.raises(ValueError, match="collapsed|staged geometry"):
        session.process("50", True)
    assert not host.layer.events and not host.events


@pytest.mark.parametrize("lock", ["layer", "outline"])
@pytest.mark.parametrize("during_staging", [False, True])
def test_first_master_locks_block_capture_and_publication(host, lock, during_staging):
    host.occ.layer = Layer("Bold", [Shape([square(30)])])
    host.glyph.layers.append(host.occ.layer)
    shape = host.layer.shapes[0]

    def lock_target():
        if lock == "layer":
            host.layer.isLocked = True
        else:
            shape.contentLocked = True

    if during_staging:
        session = Session(host.backend)
        construct = host.native.flContour

        def lock_after_clone(nodes, closed):
            lock_target()
            return construct(nodes, closed=closed)

        host.native.flContour = lock_after_clone
        with pytest.raises(ValueError, match="locked"):
            session.process("100", True)
    else:
        lock_target()
        with pytest.raises(ValueError, match="locked"):
            Session(host.backend)
    assert not host.layer.events and not host.events


def test_read_only_source_and_retained_shape_locks_do_not_block_process(host):
    host.occ.layer = Layer("Bold", [Shape([square(30)])])
    host.glyph.layers.append(host.occ.layer)
    host.layer.shapes.append(Shape())
    session = Session(host.backend)
    host.occ.layer.isLocked = host.occ.layer.shapes[0].contentLocked = True
    for shape in host.layer.shapes[1:]:
        shape.contentLocked = True
    assert session.process("100", True)
    assert session.cancel()


@pytest.mark.parametrize(
    "change",
    ["mark", "note", "raw", "component", "master", "context", "selection", "closed"],
)
def test_process_refuses_changed_native_source_before_mutation(host, change):
    session = Session(host.backend)
    if change == "mark":
        host.layer.mark = 30
    elif change == "note":
        host.layer.note = "edited"
    elif change == "raw":
        host.layer.shapes[0].contours[0].nodes()[0].nodeState ^= 8
    elif change == "component":
        host.layer.shapes[1].shapeData.componentLayer = "Bold"
    elif change == "master":
        host.package.master = "Bold"
    elif change == "context":
        host.selection.context = (10, "Regular", "editor", 2)
    elif change == "selection":
        host.selection.occurrences = ()
    else:
        host.workspace.packages = list
    with pytest.raises(
        (ValueError, NativeAdapterError),
        match="changed|registered|selection|context|master",
    ):
        session.process("80", True)
    assert not host.layer.events


def test_cancel_allows_only_selection_change(host):
    session = Session(host.backend)
    session.process("80", True)
    host.selection.occurrences = ()
    assert session.cancel()


@pytest.mark.parametrize(
    "unsupported", ["auto", "hint", "tt", "nested", "builder", "singular", "quadratic"]
)
def test_unsupported_native_capture_is_whole_call_refusal(host, unsupported):
    own = host.layer.shapes[0]
    if unsupported == "auto":
        host.layer.autoLayer = True
    elif unsupported == "hint":
        host.layer.guidelines = [NS(id=8, isHint=True)]
    elif unsupported == "tt":
        host.layer.ttData = NS(hasHints=lambda: True)
    elif unsupported == "nested":
        own.isComposite = True
    elif unsupported == "builder":
        own.shapeData.builder = NS(isNull=False)
    elif unsupported == "singular":
        own.transform = Transform(scale=0)
    else:
        own.contours[0].isTT = True
    with pytest.raises((ValueError, NativeAdapterError)):
        Session(host.backend)
    assert not host.layer.events


def test_copy_failure_and_expired_deadline_leave_font_untouched(host):
    session = Session(host.backend)
    host.layer.shapes[0].fail_clone = True
    with pytest.raises(NativeAdapterError, match="staging|clone"):
        session.process("80", True)
    assert not host.layer.events
    with pytest.raises(TimeoutError):
        host.backend.capture(monotonic() - 1)


def test_failed_insert_restores_geometry_and_diagnoses_failure(host):
    session = Session(host.backend)
    old = host.layer.shapes[0]
    host.layer.fail_insert = 1
    with pytest.raises(NativeAdapterError, match="failed"):
        session.process("80", True)
    assert host.layer.shapes[0] is old
    assert host.layer.shapes[1].isComponent
    with pytest.raises(NativeAdapterError, match="failed|reopen"):
        session.process("80", True)


def test_duplicate_batch_occurrences_preserve_order_and_close(host):
    host.selection.occurrences = (host.occ, host.occ)
    session = Session(host.backend)
    assert (
        len(session.source.layers) == 2
        and session.process("80", False)
        and session.closed
    )


def test_multishape_provenance_does_not_move_paths_between_styles(host):
    second = Shape([square(400)])
    second.shapeData.name = "second"
    host.layer.shapes.insert(1, second)
    session = Session(host.backend)
    assert session.process("80", True)
    assert [s.shapeData.name for s in host.layer.shapes] == ["group", "second", "group"]
    assert min(n.position.x() for n in host.layer.shapes[1].contours[0].nodes()) == 400


def test_empty_output_is_refused_before_history(host):
    session = Session(host.backend)
    with pytest.raises((ValueError, NativeAdapterError), match="empty|collapsed"):
        session.process("1000", False)
    assert not host.layer.events


def test_different_preview_planes_keep_original_multishape_provenance(host):
    second = Shape([square(400)])
    host.layer.shapes.insert(1, second)
    session = Session(host.backend)
    assert session.process("80", True)
    assert session.process("110", True)
    assert min(n.position.x() for n in host.layer.shapes[1].contours[0].nodes()) == 400
    assert session.cancel()


def test_mixed_open_paths_drop_only_per_source_rule_and_restore(host):
    open_path = square(500)
    open_path.closed = False
    host.layer.shapes[0].contours.append(open_path)
    session = Session(host.backend)
    assert len(session.source.layers[0].paths) == 2
    session.process("80", True)
    assert len(host.layer.shapes[0].contours) == 1
    session.cancel()
    assert [c.closed for c in host.layer.shapes[0].contours] == [True, False]


def test_cross_layer_multishape_ambiguity_has_no_native_history(host):
    host.layer.shapes.insert(1, Shape([square(400)]))
    auxiliary = Layer("Other", [Shape([square()])])
    host.glyph.layers.append(auxiliary)
    host.occ.layer = auxiliary
    session = Session(host.backend)
    with pytest.raises(ValueError, match="correspondence"):
        session.process("80", True)
    assert host.layer.events == []


@pytest.mark.parametrize(
    "failure", ["notification", "update", "recovery", "postflight"]
)
def test_late_failures_poison_and_retain_diagnosed_history(host, failure):
    session = Session(host.backend)
    if failure == "notification":

        def notify(*args):
            raise RuntimeError("notification failed")

        host.native.flItems = lambda: NS(notifyChangesApplied=notify)
    elif failure == "update":
        host.layer.fail_update = True
    elif failure == "recovery":
        host.layer.fail_insert = 2
    else:

        def corrupt(*args):
            host.events.append(args)
            host.layer.note = "observer change"

        host.native.flItems = lambda: NS(notifyChangesApplied=corrupt)
    with pytest.raises(NativeAdapterError, match="failed") as caught:
        session.process("80", True)
    assert host.backend.poisoned
    if failure != "postflight":
        assert caught.value.errors
    with pytest.raises(NativeAdapterError, match="failed"):
        session.cancel() if session.processed else session.process("80", True)


def test_cancel_context_provider_works_after_invalid_selection(host):
    session = Session(host.backend)
    session.process("80", True)
    host.backend.context_provider = lambda deadline: host.selection.context

    def invalid(deadline):
        raise ValueError("selection cannot resolve")

    host.backend.provider = invalid
    assert session.cancel()


def test_auto_dependant_scan_refuses_entire_capture(host):
    dependent = Glyph("dependent", [Layer("Regular", [Shape(component=True)])])
    dependent.layers[0].autoLayer = True
    dependent.layers[0].shapes[0].shapeData.componentGlyph = "a"
    host.font.glyphs.append(NS(name="dependent"))
    host.package.findName = lambda name: {"a": host.glyph, "dependent": dependent}.get(
        name
    )
    with pytest.raises(ValueError, match="automatic dependants"):
        Session(host.backend)
    assert host.layer.events == []


@pytest.mark.parametrize(
    "change",
    [
        "glyph",
        "layer",
        "carrier",
        "no-master",
        "missing-master",
        "empty",
        "cross-package",
    ],
)
def test_missing_or_unbound_native_sources_refuse_capture(host, change):
    if change == "glyph":
        host.package.findName = lambda name: None
    elif change == "layer":
        host.occ.layer = Layer("gone", [Shape([square()])])
    elif change == "carrier":
        host.font.id = 99
    elif change == "no-master":
        host.package.masters = []
    elif change == "missing-master":
        host.package.masters = ["gone"]
    elif change == "empty":
        host.selection.occurrences = ()
    else:
        other = NS(**vars(host.occ))
        other.package = NS(id=999)
        host.selection.occurrences = (host.occ, other)
    with pytest.raises(ValueError):
        Session(host.backend)
    assert host.layer.events == []


def test_lib_and_segment_boundaries_refuse_opaque_or_nonfinite_data(host):
    host.layer.lib = {"object": object()}
    with pytest.raises(ValueError, match="opaque"):
        Session(host.backend)
    host.layer.lib = {"float": float("nan")}
    with pytest.raises(ValueError, match="nonfinite"):
        Session(host.backend)
    host.layer.lib = {"float": 2.5, "none": None, "data": b"x"}
    host.layer.shapes[0].contours[0].segments = lambda: [(Point(0, 0),)]
    with pytest.raises(ValueError, match="line or cubic"):
        Session(host.backend)


def test_capture_read_twice_and_final_deadline_fence(host):
    calls = 0
    original = host.backend.provider

    def changing(deadline):
        nonlocal calls
        result = original(deadline)
        calls += 1
        if calls == 2:
            result.context = ("changed",)
        return result

    host.backend.provider = changing
    with pytest.raises(ValueError, match="during capture"):
        Session(host.backend)
    assert host.layer.events == []


def test_native_clone_must_detach_data_and_preserve_counts(host):
    session = Session(host.backend)
    host.layer.shapes[0].clone = lambda: host.layer.shapes[0]
    with pytest.raises(ValueError, match="detach"):
        session.process("80", True)
    assert not host.layer.events


def test_unchanged_open_input_colors_without_geometry_swaps(host):
    host.layer.shapes[0].contours[0].closed = False
    host.layer.shapes[0].contentLocked = True
    session = Session(host.backend)
    session.process("80", True)
    assert host.layer.mark == 280
    assert all(event[0] not in ("remove", "insert") for event in host.layer.events)
    session.cancel()


def test_default_provider_is_imported_lazily(host, monkeypatch):
    import fontlabapp.masters.layers.selection as provider

    read = host.backend.provider

    def targets(deadline: float, *, editing: bool = False) -> NS:
        assert editing
        return read(deadline)

    monkeypatch.setattr(provider, "capture", targets)
    monkeypatch.setattr(
        provider,
        "document_context",
        lambda deadline: host.selection.context,
        raising=False,
    )
    host.backend.provider = None
    session = Session(host.backend)
    session.process("80", True)
    assert session.cancel()


def test_forged_or_duplicate_apply_plan_refused(host):
    session = Session(host.backend)
    with pytest.raises(ValueError, match="belong"):
        host.backend.check(object(), selection=True, deadline=monotonic() + 1)
    with pytest.raises(ValueError, match="already"):
        host.backend.capture(monotonic() + 1)
    before = tuple(session.current.values())
    with pytest.raises(ValueError, match="one before/after"):
        host.backend.apply(
            session.source,
            before + before,
            before + before,
            restore=False,
            deadline=monotonic() + 1,
        )
    with pytest.raises(ValueError, match="bound native target"):
        host.backend.apply(
            session.source, before, before, restore=False, deadline=monotonic() + 1
        )
    assert not host.layer.events


def test_empty_target_can_receive_selected_auxiliary_paths_and_cancel(host):
    host.layer.shapes = host.layer.shapes[1:]
    component = host.layer.shapes[0]
    auxiliary = Layer("Other", [Shape([square()])])
    host.glyph.layers.append(auxiliary)
    host.occ.layer = auxiliary
    session = Session(host.backend)
    assert session.process("80", True)
    assert host.layer.shapes[0] is component and len(host.layer.shapes) == 2
    session.process("110", True)
    assert session.cancel() and host.layer.shapes == [component]


def test_poisoned_backend_retains_recovery_handles_and_error(host):
    session = Session(host.backend)
    host.layer.fail_insert = 1
    with pytest.raises(NativeAdapterError):
        session.process("80", True)
    assert host.backend.poisoned and host.backend.recovery and host.backend.error


def test_capture_source_changes_during_second_read_can_retry(host):
    original = host.backend.provider
    calls = 0

    def change(deadline):
        nonlocal calls
        calls += 1
        if calls == 3:
            host.layer.note = "changed during read"
        return original(deadline)

    host.backend.provider = change
    with pytest.raises(ValueError, match="source changed"):
        Session(host.backend)
    host.backend.provider = original
    assert Session(host.backend).source.layers


def test_deadline_during_staging_refuses_before_history(host, monkeypatch):
    from fontlabapp.contours.angularizzle import _native_records as records

    session = Session(host.backend)
    original = records._check_deadline
    calls = 0

    def expire(deadline):
        nonlocal calls
        calls += 1
        if calls == 70:
            raise TimeoutError("owned staging deadline")
        original(deadline)

    monkeypatch.setattr(records, "_check_deadline", expire)
    with pytest.raises(TimeoutError):
        session.process("80", True)
    assert not host.layer.events


def test_expiry_during_publication_retains_history_and_disables_writer(
    host, monkeypatch
):
    from fontlabapp.contours.angularizzle import _native_write as writer

    session = Session(host.backend)
    original = writer._check_deadline
    publishing = False
    calls = 0

    def expire(deadline):
        nonlocal calls
        if publishing:
            calls += 1
            if calls == 6:
                raise TimeoutError("owned publication deadline")
        original(deadline)

    original_publish = writer.publish

    def publish(*args, **kwargs):
        nonlocal publishing
        publishing = True
        return original_publish(*args, **kwargs)

    monkeypatch.setattr(writer, "_check_deadline", expire)
    monkeypatch.setattr("fontlabapp.contours.angularizzle.native.publish", publish)
    with pytest.raises(NativeAdapterError) as caught:
        session.process("80", True)
    assert isinstance(caught.value.errors[0], TimeoutError)
    assert host.backend.poisoned and host.events


@pytest.mark.parametrize("failure", ["count", "rejection", "clone-count"])
def test_bad_native_construction_cannot_reach_history(host, failure):
    session = Session(host.backend)
    if failure == "count":
        host.native.flContour = lambda nodes, closed: Contour(nodes[:-1], closed=closed)
    elif failure == "rejection":
        original = host.layer.shapes[0].clone

        def clone():
            value = original()
            value.addContour = lambda *args: None
            return value

        host.layer.shapes[0].clone = clone
    else:
        original = host.layer.shapes[0].clone

        def clone():
            value = original()
            value.contours.clear()
            return value

        host.layer.shapes[0].clone = clone
    with pytest.raises(ValueError):
        session.process("80", True)
    assert host.layer.events == []


def test_stamp_failures_still_attempt_history_notification(host, monkeypatch):
    session = Session(host.backend)

    def denied(self, value):
        raise RuntimeError("date setter failed")

    monkeypatch.setattr(
        Glyph, "lastModified", property(lambda self: "old date", denied), raising=False
    )
    with pytest.raises(NativeAdapterError) as caught:
        session.process("80", True)
    assert len(caught.value.errors) == 2
    assert host.events and host.backend.poisoned


def test_closed_registration_precedes_old_child_reads(host):
    session = Session(host.backend)
    host.backend.context_provider = lambda deadline: host.selection.context
    host.workspace.packages = list
    host.backend._bound[next(iter(host.backend._bound))].glyph = object()
    with pytest.raises(ValueError, match="registered"):
        host.backend.check(session.source, selection=False, deadline=monotonic() + 1)
    assert not host.layer.events


def test_replaced_or_removed_child_identity_is_rejected(host):
    session = Session(host.backend)
    original_find = host.package.findName
    host.package.findName = lambda name: Glyph("a", host.glyph.layers)
    with pytest.raises(ValueError, match="identity changed"):
        session.process("80", True)
    host.package.findName = original_find
    replacement = deepcopy(host.layer)
    replacement.id = identity()
    host.glyph.layers = [replacement]
    with pytest.raises(ValueError, match="layer identity changed"):
        session.process("80", True)


def test_invalid_path_plan_cannot_mutate_native_geometry(host):
    from dataclasses import replace

    from fontlabapp.contours.angularizzle.model import Path, Segment

    session = Session(host.backend)
    before = tuple(session.current.values())
    bad = Path((Segment(((0.0, 0.0), (5.0, 0.0))),) * 3)
    after = (replace(before[0], paths=(bad,), color=8),)
    with pytest.raises(ValueError, match="continuous"):
        host.backend.apply(
            session.source, before, after, restore=False, deadline=monotonic() + 1
        )
    assert not host.layer.events


def test_external_undo_history_change_invalidates_preview(host):
    session = Session(host.backend)
    session.process("80", True)
    host.glyph._history += 1
    with pytest.raises(ValueError, match="source changed"):
        session.cancel()
    assert not session.closed


@pytest.mark.parametrize("damage", ["geometry", "transform", "topology"])
def test_clone_damage_is_refused_before_any_history(host, damage):
    session = Session(host.backend)
    original = host.layer.shapes[0].clone

    def clone():
        value = original()
        if damage == "geometry":
            value.contours[0].nodes()[0].position = Point(1, 2)
        elif damage == "transform":
            value.transform = Transform(99)
        else:
            value.contours[0].closed = False
        return value

    host.layer.shapes[0].clone = clone
    with pytest.raises(ValueError, match="clone changed"):
        session.process("80", True)
    assert not host.layer.events


def test_cubic_native_segment_capture_process_and_raw_cancel(host):
    contour = host.layer.shapes[0].contours[0]
    nodes = contour.nodes()
    nodes[0].position = Point(0, 0)
    nodes[1].position = Point(200, 0)
    nodes[2].position = Point(200, 200)
    nodes[3].position = Point(0, 200)
    nodes[1].nodeState = 4 | 0x3008
    nodes[2].nodeState = 4
    contour.segments = lambda: [
        tuple(n.position for n in nodes),
        (nodes[-1].position, nodes[0].position),
    ]
    session = Session(host.backend)
    assert len(session.source.layers[0].paths[0].segments[0].points) == 4
    assert session.process("80", True) and session.cancel()
    assert host.layer.shapes[0].contours[0].nodes()[1].nodeState == 0x300C


def test_deadline_is_checked_between_native_shape_detachment_and_attachment(
    host, monkeypatch
):
    from fontlabapp.contours.angularizzle import _native_write as writer

    session = Session(host.backend)
    original = writer._check_deadline
    expired = False

    def expire(deadline):
        nonlocal expired
        if (
            deadline is not None
            and any(event[0] == "remove" for event in host.layer.events)
            and not expired
        ):
            expired = True
            raise TimeoutError("expired after native detach")
        original(deadline)

    monkeypatch.setattr(writer, "_check_deadline", expire)
    before = tuple(host.layer.shapes)
    with pytest.raises(NativeAdapterError) as caught:
        session.process("80", True)
    assert tuple(host.layer.shapes) == before
    assert caught.value.geometry_recovery_attempted


def test_notification_only_error_does_not_claim_geometry_rollback(host):
    session = Session(host.backend)

    def denied(*args):
        raise RuntimeError("notify denied")

    host.native.flItems = lambda: NS(notifyChangesApplied=denied)
    with pytest.raises(NativeAdapterError) as caught:
        session.process("80", True)
    assert not caught.value.geometry_recovery_attempted


def test_deadline_aware_dependency_walk_handles_cycles_and_manual_chains():
    from fontlabapp.contours.angularizzle.native import _unsafe_dependants

    records = (
        ("manual", False, ("a",)),
        ("auto", True, ("manual",)),
        ("a", False, ("auto",)),
    )
    assert _unsafe_dependants(records, {"a"}, monotonic() + 1) == ["auto"]
    with pytest.raises(TimeoutError):
        _unsafe_dependants(records, {"a"}, monotonic() - 1)


def test_clone_style_loss_is_refused_before_native_history(host):
    session = Session(host.backend)
    original = host.layer.shapes[0].clone

    def clone():
        value = original()
        value.opacity = 0.5
        return value

    host.layer.shapes[0].clone = clone
    with pytest.raises(ValueError, match="retained shape style"):
        session.process("80", True)
    assert not host.layer.events


def test_untouched_singular_component_transform_does_not_narrow_source_scope(host):
    component = host.layer.shapes[1]
    component.transform = Transform(scale=0)
    session = Session(host.backend)
    session.process("80", True)
    session.cancel()
    assert host.layer.shapes[1] is component and component.transform.scale == 0


def linked_session(host, anchor_x=22):
    layer = host.layer
    layer.shapes.append(Shape())
    layer.metricsLeft = "=H"
    layer.anchors.append(NS(id=identity(), name="bottom", point=Point(anchor_x, 0)))
    layer.update()  # Settle the opening metrics before capturing a preview.
    auxiliary = Layer("Other", [Shape([square(30)])])
    host.glyph.layers.append(auxiliary)
    host.occ.layer = auxiliary
    return Session(host.backend)


def test_process_when_undo_leaves_users_out_then_backend_names_them(host, monkeypatch):
    from fontlabapp.contours.angularizzle import native as api

    asked = []
    monkeypatch.setattr(api.history, "_left_out", lambda *args: asked.append(args) or ["left"])
    monkeypatch.setattr(api.history, "_undo_note", lambda left: "Undo note." if left == ["left"] and host.events else "")
    assert Session(host.backend).process("100", True)
    assert host.backend.undo_note == "Undo note."
    layers, glyphs, facts = asked[0]
    assert [layer.id for layer in layers] == [host.layer.id] and [g.name for g in glyphs] == [host.glyph.name]
    assert isinstance(facts, api.history.AutoFacts)


def test_linked_settlement_to_origin_reports_undo(host):
    session = linked_session(host, anchor_x=-506)
    assert host.layer.anchors[0].point.x() == -238
    with pytest.raises(NativeAdapterError, match="bottom.*0, 0.*Undo"):
        session.process("100", True)
    assert host.backend.poisoned


def test_linked_reset_to_opening_origin_refused_before_history(host):
    session = linked_session(host, anchor_x=-268)
    assert session.process("100", True)
    assert host.layer.anchors[0].point.x() == 238
    host.layer.events.clear()
    host.events.clear()
    with pytest.raises(ValueError, match="bottom.*0, 0"):
        session.cancel()
    assert not host.layer.events and not host.events


def test_cancel_cannot_reset_a_component_on_a_locked_layer(host):
    session = linked_session(host)
    assert session.process("100", True)
    component = host.layer.shapes[1]
    assert component.contentLocked  # native value for every component
    host.layer.isLocked = True
    host.layer.events.clear()
    with pytest.raises(ValueError, match="locked"):
        session.cancel()
    assert component.transform.tx == 506 and not host.layer.events
    host.layer.isLocked = False
    assert session.cancel()


def test_stale_linked_preview_refreshes_once_before_first_write(host):
    host.layer.currentHistoryState = lambda: 5
    session = linked_session(host)
    original = list(host.layer.shapes)
    calls = []

    def notify(title, items, *flags):
        calls.append((title, items, list(host.layer.shapes), flags))

    host.native.flItems = lambda: NS(notifyChangesApplied=notify)
    with pytest.raises(ValueError):
        session.process("0", True)
    assert not calls
    assert session.process("100", True)
    assert session.process("50", True)
    assert session.cancel()
    assert calls[0] == ("Before Angularizzle", [host.layer, host.glyph], original, ())
    assert [call[0] for call in calls[1:]] == ["Angularizzle"] * 3


def test_history_refresh_cannot_unlock_a_write_to_a_newly_locked_outline(host):
    host.layer.currentHistoryState = lambda: 5
    session = linked_session(host)
    original = host.layer.shapes[0]

    def notify(title, items, *flags):
        if title == "Before Angularizzle":
            original.contentLocked = True

    host.native.flItems = lambda: NS(notifyChangesApplied=notify)
    with pytest.raises(ValueError, match="locked"):
        session.process("100", True)
    assert host.layer.shapes[0].id == original.id
    assert not any(e[0] == "remove" for e in host.layer.events)


def test_stale_cancel_before_preview_leaves_history_alone(host):
    host.layer.currentHistoryState = lambda: 5
    assert linked_session(host).cancel()
    assert not host.events


def test_linked_apply_repeat_and_cancel_preserve_fences(host):
    session = linked_session(host)
    layer = host.layer
    component, empty = layer.shapes[1:]

    def positions():
        return (
            component.transform.tx,
            empty.transform.tx,
            layer.anchors[0].point.x(),
            layer.advanceWidth,
        )

    opening = positions()
    assert opening == (268, 268, 290, 868)
    assert session.process("100", True)
    preview = session.current[session.source.layers[0].key]
    assert preview.paths[0].segments[0].points[0] == (268, 0)
    first = positions()
    assert session.process("50", True)
    second = positions()
    assert session.cancel()
    assert positions() == opening
    assert first == second == (506, 506, 528, 1106)
    assert layer.shapes[1:] == [component, empty] and layer.mark == 280
    assert not host.backend.poisoned


@pytest.mark.parametrize("rounded", [True, False])
@pytest.mark.parametrize("step,count", [("16", 52), ("80", 12)])
def test_linked_fractional_preview_keeps_cancel_available(host, rounded, step, count):
    if not rounded:
        host.native.flNode = Node
    session = linked_session(host)
    opening = session.source.layers[0]
    assert session.process("100", True)
    assert len(host.layer.shapes[0].contours[0].nodes()) == 8
    assert session.process(step, True)
    assert len(host.layer.shapes[0].contours[0].nodes()) == count
    assert len(session.current[opening.key].paths[0].segments) == count
    assert not host.backend.poisoned
    assert session.cancel()
    assert session.current[opening.key].paths == opening.paths


def test_linked_unsettled_opening_cannot_claim_exact_cancel(host):
    host.layer.metricsLeft = "=H"
    host.layer.anchors.append(NS(id=identity(), name="bottom", point=Point(22, 0)))
    session = Session(host.backend)
    assert session.process("100", True)
    assert host.layer.shapes[1].transform.tx == 268
    assert host.layer.anchors[0].point.x() == 290
    assert host.layer.advanceWidth == 868
    assert session.process("100", True)
    # The host applies the link even on Cancel, changing the opening geometry.
    with pytest.raises(NativeAdapterError, match="verification"):
        session.cancel()
    assert host.backend.poisoned


def test_linked_same_plane_does_not_repeat_shift(host):
    session = linked_session(host)
    assert session.process("100", True) and session.process("100", True)
    assert host.layer.shapes[1].transform.tx == 506
    assert session.cancel()
    assert host.layer.advanceWidth == 868


def test_linked_repeat_failure_restores_previous_placements(host):
    session = linked_session(host)
    assert session.process("100", True)
    layer = host.layer
    layer.fail_update = True
    with pytest.raises(NativeAdapterError, match="failed"):
        session.process("50", True)
    assert layer.shapes[1].transform.tx == 506
    assert layer.shapes[2].transform.tx == 506
    assert layer.anchors[0].point.x() == 528
    assert layer.advanceWidth == 1106


def test_linked_anchor_edit_refuses_cancel_before_history(host):
    session = linked_session(host)
    assert session.process("100", True)
    host.layer.anchors[0].point = Point(51, 22)
    host.events.clear()
    with pytest.raises(ValueError, match="source changed"):
        session.cancel()
    assert not host.events


@pytest.mark.parametrize("damage", ["advance", "common shift", "empty element"])
def test_linked_cancel_verifies_opening_geometry(host, damage):
    session = linked_session(host)
    assert session.process("100", True)

    def corrupt():
        if damage == "advance":
            host.layer.advanceWidth += 1
        elif damage == "empty element":
            host.layer.shapes[2].transform.tx = 506
        else:
            for shape in host.layer.shapes:
                shape.transform.tx += 1
            pin = host.layer.anchors[0]
            pin.point = Point(pin.point.x() + 1, pin.point.y())

    host.native.UpdateAll = corrupt
    with pytest.raises(NativeAdapterError, match="verification"):
        session.cancel()
    assert host.backend.poisoned and not session.closed


@pytest.mark.parametrize("damage", ["metadata", "component", "anchor", "node"])
def test_linked_angularizzle_rejects_independent_damage(host, damage):
    host.layer.metricsLeft = "=H"
    host.layer.anchors.append(NS(id=identity(), name="bottom", point=Point(22, 0)))
    session = Session(host.backend)

    def corrupt():
        if damage == "metadata":
            host.layer.shapes[0].shapeData.note = "lost"
        elif damage == "component":
            host.layer.shapes[1].transform.tx += 1
        elif damage == "anchor":
            host.layer.anchors[0].point = Point(0, 0)
        else:
            host.layer.shapes[0].contours[0].nodes()[0].position = Point(0, 1)

    host.native.UpdateAll = corrupt
    with pytest.raises(NativeAdapterError, match="verification"):
        session.process("100", True)
    assert host.backend.poisoned


def test_process_refuses_embedded_background_switch(host):
    session = Session(host.backend)
    host.selection.occurrences[0].layer = NS(id=host.layer.id, isGeometryView=True)
    with pytest.raises(ValueError, match="Select the foreground layer first"):
        session.process("80", True)
    assert not host.layer.events
