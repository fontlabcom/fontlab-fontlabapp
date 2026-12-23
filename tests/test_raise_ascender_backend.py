# this_file: tests/test_raise_ascender_backend.py
"""Whole adapter/model/writer sequential actions with source-shaped owned doubles."""

import os
from time import monotonic
from types import SimpleNamespace as NS

import pytest

import fontlabapp.contours.raise_ascender._capture as capture
import fontlabapp.contours.raise_ascender.native as api

if os.environ.get("FONTLABAPP_TEST_QT5") == "1":
    from PyQt5 import QtCore as C
else:
    from PySide6 import QtCore as C
from test_raise_ascender_geometry import Node, fixture as geometry_layer


def setup(monkeypatch, repeated=True, auto=False, queue=()):
    events = []
    layer = geometry_layer()
    layer.id, layer.isNull, layer.isValid = 10, False, True
    layer.checkInitHistoryState = lambda value: events.append("layer:history")
    layer.removeShape = lambda old: layer.shapes.remove(old)
    layer.insertShape = lambda index, shape: layer.shapes.insert(index, shape)
    layer.changed = lambda: events.append("changed")
    layer.update = lambda: True
    glyph = NS(id=20, name="A", isNull=False, layers=[layer])
    glyph.checkInitHistoryState = lambda value: events.append("glyph:history")
    layer.glyph = glyph
    package = NS(id=30, findName=lambda name: glyph)
    glyph.package = package
    document = NS(package=package, context=(30, "Regular", "font"), carriers=())
    monkeypatch.setattr(api, "current_package", lambda: package)
    monkeypatch.setattr(
        api,
        "selected",
        lambda all_layers, deadline: (
            document,
            ((glyph, layer),) * (2 if repeated else 1),
        ),
    )
    monkeypatch.setattr(api, "masters", lambda package, deadline: (("Regular", 500.0),))
    deps = ((20, "A", ((10, "Regular.aux", auto, ()),)),)
    monkeypatch.setattr(api, "dependencies", lambda package, deadline: deps)

    def notify(*args):
        events.append("notify")

    native = NS(
        flGlyph=NS(updatedFgGlyphs=lambda: queue),
        flItems=lambda: NS(notifyChangesApplied=notify),
    )
    monkeypatch.setattr(
        api, "_native", lambda name: native if name == "fontlab" else NS(QtCore=C)
    )
    return api.Backend(), layer, events, document


def test_complete_repeated_negative_action_single_changed_scope_then_noop(monkeypatch):
    backend, layer, events, _doc = setup(monkeypatch)
    result = backend.execute("-20", False)
    assert result == {
        "occurrences": 2,
        "undo_steps": 1,
        "nodes": 1,
        "pending_updates": (),
        "pending_note": "",
    }
    assert layer.shapes[0].contours[0].nodes()[1].position.y() == 500
    assert events.count("notify") == 1 and events.count("layer:history") == 1


def test_raise_when_undo_leaves_users_out_then_result_names_them(monkeypatch):
    backend, layer, _events, _doc = setup(monkeypatch)
    asked = []
    monkeypatch.setattr(api.history, "_left_out", lambda *args: asked.append(args) or ["left"])
    monkeypatch.setattr(api.history, "_undo_note", lambda left: "Undo note." if left == ["left"] and "notify" in _events else "")
    assert backend.execute("-20", False)["undo_note"] == "Undo note."
    assert asked == [([layer], [layer.glyph], api.history.auto_facts([("A", False, ())]))]


def test_repeated_positive_action_keeps_two_distinct_history_notifications(monkeypatch):
    backend, layer, events, _doc = setup(monkeypatch)
    result = backend.execute("10", False)
    assert result == {
        "occurrences": 2,
        "undo_steps": 2,
        "nodes": 2,
        "pending_updates": (),
        "pending_note": "",
    }
    assert events.count("notify") == 2
    assert layer.shapes[0].contours[0].nodes()[1].position.y() == 540


def _round_position(node, value):
    node.xy = tuple(round(v) for v in value)


@pytest.mark.parametrize(
    "scale,amount,repeated", [(1, "0.4", False), (3, "1", False), (1, "0.4", True)]
)
def test_raise_when_rounding_erases_move_then_keep_owner_and_history(
    monkeypatch, scale, amount, repeated
):
    backend, layer, events, _ = setup(monkeypatch, repeated=repeated)
    layer.shapes[0].transform.scale(1, scale)
    monkeypatch.setattr(Node, "position", Node.position.setter(_round_position))
    result = backend.execute(amount, False)
    assert result["nodes"] == result["undo_steps"] == 0
    assert layer.shapes[0].id == 31 and not events


def test_raise_counts_only_stored_moves_and_keeps_unmoved_shapes(monkeypatch):
    backend, layer, events, _ = setup(monkeypatch, repeated=False)
    scaled = geometry_layer().shapes[0]
    scaled.id = 32
    scaled.transform.scale(1, 3)
    layer.shapes.append(scaled)
    monkeypatch.setattr(Node, "position", Node.position.setter(_round_position))
    result = backend.execute("1", False)
    assert result["nodes"] == result["undo_steps"] == events.count("notify") == 1
    assert [shape.id for shape in layer.shapes] == [131, 32]


def test_noop_ignores_pending_queue_and_automatic_writer_limits_without_history(
    monkeypatch,
):
    backend, layer, events, _doc = setup(monkeypatch, auto=True, queue=(99,))
    layer.autoLayer = True
    assert backend.execute("0", False)["undo_steps"] == 0
    assert not events


@pytest.mark.parametrize("per_glyph", [False, True])
def test_all_layers_checks_stored_layer_instead_of_displayed_instance(
    monkeypatch: pytest.MonkeyPatch, per_glyph: bool
) -> None:
    backend, layer, events, doc = setup(monkeypatch)
    layer.isMaskLayer = False
    instance = geometry_layer()
    instance.name, instance.id = "#instance", 11
    instance.glyph = layer.glyph
    instance.isMaskLayer, instance.isNull, instance.isValid = False, False, True
    layer.glyph.layers = (layer, instance)
    info = NS(
        glyph=layer.glyph,
        isSelected=True,
        activeLayer=None if per_glyph else instance,
        isEditable=False,
    )
    doc.context = (30, "Regular", "editor")
    doc.blocks = (NS(glyphsCount=lambda: 1, getGlyphAt=lambda index: info),)
    monkeypatch.setattr(capture.selection, "_document", lambda deadline: doc)
    monkeypatch.setattr(api, "selected", capture.selected)
    layer.isLocked = True
    with pytest.raises(ValueError, match="Locked"):
        backend.execute("10", True)
    assert not events
    layer.isLocked = False
    assert backend.execute("10", True)["nodes"] == 1
    assert layer.shapes[0].contours[0].nodes()[1].position.y() == 530
    assert instance.shapes[0].contours[0].nodes()[1].position.y() == 520


def test_automatic_dependants_refuse_before_any_history(monkeypatch):
    backend, layer, events, _doc = setup(monkeypatch)
    deps = ((21, "B", ((11, "Bold", True, ("A",)),)),)
    monkeypatch.setattr(api, "dependencies", lambda *args: deps)
    with pytest.raises(ValueError, match="Automatic dependants"):
        backend.execute("10", False)
    assert not events and layer.shapes[0].id == 31


def test_automatic_sibling_skips_owner_at_preview_and_apply(monkeypatch):
    backend, layer, events, doc = setup(monkeypatch, repeated=False)
    other = geometry_layer()
    other.id, other.isNull, other.isValid = 11, False, True
    other.glyph = NS(name="B", id=21, package=doc.package)
    deps = ((21, "B", ((11, "Regular.aux", False, ()), (12, "Bold", True, ()))),)
    monkeypatch.setattr(api, "dependencies", lambda *args: deps)
    targets = [(other.glyph, other)]
    monkeypatch.setattr(api, "selected", lambda *args: (doc, targets))
    preview = backend.capture(True, monotonic() + 5)
    assert not preview.rows and "B/Bold" in preview.skipped
    with pytest.raises(ValueError, match="B/Bold"):
        backend.execute("10", True)
    assert not events
    targets.append((layer.glyph, layer))
    result = backend.execute("10", False)
    assert result["skipped"] == preview.skipped
    assert result["nodes"] == events.count("notify") == 1
    assert other.shapes[0].contours[0].nodes()[1].position.y() == 520


@pytest.mark.parametrize("reason", ["shape", "layer", "automatic"])
def test_raise_when_protected_then_skip_by_name_and_keep_repeats(monkeypatch, reason):
    backend, layer, events, doc = setup(monkeypatch)
    blocked = geometry_layer()
    blocked.id, blocked.isNull, blocked.isValid = 11, False, True
    blocked.glyph = NS(name="B", id=21, package=doc.package, isNull=False)
    blocked.shapes[0].contentLocked = reason == "shape"
    blocked.isLocked = reason == "layer"
    blocked.autoLayer = reason == "automatic"
    targets = [(blocked.glyph, blocked)]
    monkeypatch.setattr(api, "selected", lambda *args: (doc, targets))
    with pytest.raises(ValueError, match="B/Regular.aux"):
        backend.execute("10", False)
    assert not events
    targets.extend([(layer.glyph, layer)] * 2)
    before = backend.capture(False, monotonic() + 5)
    targets.reverse()
    assert backend.capture(False, monotonic() + 5) != before
    result = backend.execute("10", False)
    assert "B/Regular.aux" in result["skipped"]
    assert events.count("notify") == result["undo_steps"] == 2
    assert blocked.shapes[0].contours[0].nodes()[1].position.y() == 520
    assert layer.shapes[0].contours[0].nodes()[1].position.y() == 540


def test_changed_font_or_geometry_read_refuses_before_history(monkeypatch):
    backend, layer, events, doc = setup(monkeypatch)
    doc.package.id = 31
    with pytest.raises(ValueError, match="original font"):
        backend.capture(False, monotonic() + 10)
    assert not events
    doc.package.id = 30
    original = api.read
    count = 0

    def moving(*args, **kwargs):
        nonlocal count
        count += 1
        if count == 2:
            layer.note = "changed concurrently"
        return original(*args, **kwargs)

    monkeypatch.setattr(api, "read", moving)
    with pytest.raises(ValueError, match="changed during capture"):
        backend.capture(False, monotonic() + 10)
    assert not events


def test_checked_component_closure_transitive_cycles_and_deadline():
    deps = (
        (1, "A", ((1, "Regular", False, ()),)),
        (2, "B", ((2, "Regular", False, ("A",)),)),
        (3, "C", ((3, "aux", False, ("B", "C")),)),
    )
    assert api.closure(deps, {"A"}, monotonic() + 10) == {"A", "B", "C"}
    with pytest.raises(TimeoutError):
        api.closure(deps, {"A"}, 0)


def test_named_metric_serialization_does_not_fallback_to_current_master(monkeypatch):
    package = NS(id=1, fgId=9, masters=("Regular", "Bold"))
    data = {
        "masters": [
            {"fontMaster": {"name": "Bold", "xHeight": 600}},
            {"fontMaster": {"name": "Regular"}},
        ]
    }
    monkeypatch.setattr(capture, "_native", lambda name: NS(call=lambda *a, **kw: data))
    assert capture.masters(package, monotonic() + 10) == (("Regular", 0), ("Bold", 600))
    data["masters"].pop()
    with pytest.raises(ValueError, match="unique"):
        capture.masters(package, monotonic() + 10)


def test_owner_main_thread_and_late_source_validation_refuse(monkeypatch):
    backend, layer, events, _doc = setup(monkeypatch)
    monkeypatch.setattr(api, "current_thread", lambda: object())
    with pytest.raises(RuntimeError, match="main UI"):
        backend.capture(False, monotonic() + 10)
    monkeypatch.setattr(api, "current_thread", api.main_thread)
    layer.glyph = NS(id=-1)
    with pytest.raises(ValueError, match="owner"):
        backend.capture(False, monotonic() + 10)
    assert not events


def test_source_drift_after_detached_staging_prevents_first_history(monkeypatch):
    backend, layer, events, _doc = setup(monkeypatch)
    prepare = api.prepare

    def moving(*args):
        result = prepare(*args)
        layer.note = "intervening authored edit"
        return result

    monkeypatch.setattr(api, "prepare", moving)
    with pytest.raises(ValueError, match="before history"):
        backend.execute("10", False)
    assert not events and layer.shapes[0].id == 31


def test_transitive_dependant_identity_is_enrolled_and_changed_owner_refuses(
    monkeypatch,
):
    backend, layer, _events, _doc = setup(monkeypatch)
    facts = backend.capture(False, monotonic() + 10)
    dependent = NS(id=40)
    layer.glyph.package.findName = lambda name: dependent
    deps = (*facts.dependencies, (40, "B", ((21, "Regular", False, ("A",)),)))
    assert backend._dependants(facts.rows[0], deps, monotonic() + 10) == (dependent,)
    dependent.id = -1
    with pytest.raises(ValueError, match="dependant identity"):
        backend._dependants(facts.rows[0], deps, monotonic() + 10)


def test_post_notification_callback_drift_stops_second_occurrence(monkeypatch):
    backend, layer, events, _doc = setup(monkeypatch)
    native = api._native("fontlab")

    def notify(*args):
        events.append("notify")
        layer.note = "plugin edit during notification"

    native.flItems = lambda: NS(notifyChangesApplied=notify)
    with pytest.raises(RuntimeError, match="1 completed"):
        backend.execute("10", False)
    assert events.count("notify") == 1


@pytest.mark.parametrize("all_layers", [False, True])
def test_pending_queue_is_read_once_and_disclosed_without_blocking(
    monkeypatch, all_layers
):
    backend, layer, events, _ = setup(monkeypatch, queue=(99, 100))
    native = api._native("fontlab")
    calls = []

    def queue():
        calls.append("read")
        assert len(calls) == 1, "Do not reread or clear the native queue"
        return (99, 100)

    native.flGlyph.updatedFgGlyphs = queue
    disclosure = {}
    result = backend.execute("10", all_layers, disclosure=disclosure)
    assert result["nodes"] == 2 and events.count("notify") == 2
    assert result["pending_updates"] == (99, 100)
    assert disclosure == {
        "pending_updates": (99, 100),
        "pending_note": result["pending_note"],
    }
    assert "modification dates of" in result["pending_note"] and calls == ["read"]


def test_queue_change_during_staging_is_disclosed_not_source_drift(monkeypatch):
    backend, layer, events, _ = setup(monkeypatch)
    native = api._native("fontlab")
    prepare = api.prepare

    def staging(*args):
        result = prepare(*args)
        native.flGlyph.updatedFgGlyphs = lambda: (123,)
        return result

    monkeypatch.setattr(api, "prepare", staging)
    assert backend.execute("10", False)["pending_updates"] == (123,)
    assert events.count("notify") == 2


def test_partial_failure_keeps_disclosure_and_next_noop_resets_it(monkeypatch, capsys):
    backend, layer, events, _ = setup(monkeypatch, queue=(99,))
    native = api._native("fontlab")

    def notify(*args):
        events.append("notify")
        layer.note = "callback mutation"

    native.flItems = lambda: NS(notifyChangesApplied=notify)
    disclosure = {}
    with pytest.raises(RuntimeError, match="1 completed"):
        backend.execute("10", False, disclosure=disclosure)
    assert (
        disclosure["pending_updates"] == (99,)
        and "modification dates of" in disclosure["pending_note"]
    )
    assert backend.execute("0", False, disclosure=disclosure)["pending_note"] == ""
    assert disclosure == {"pending_updates": (), "pending_note": ""}
    backend, _, _, _ = setup(monkeypatch, queue=(99,))
    backend.execute("10", False)
    assert "modification dates of" in capsys.readouterr().out, (
        "CLI callers need the same caveat"
    )


def test_early_failure_resets_disclosure_before_any_history(monkeypatch):
    backend, _, events, _ = setup(monkeypatch)
    disclosure = {"pending_updates": (99,), "pending_note": "old warning"}
    with pytest.raises(ValueError):
        backend.execute("invalid", False, disclosure=disclosure)
    assert disclosure == {"pending_updates": (), "pending_note": ""}
    assert not events


def test_cli_partial_failure_prints_queue_warning_before_undo_diagnosis(
    monkeypatch, capsys
):
    backend, layer, events, _ = setup(monkeypatch, queue=(99,))
    native = api._native("fontlab")

    def notify(*args):
        events.append("notify")
        layer.note = "callback mutation"

    native.flItems = lambda: NS(notifyChangesApplied=notify)
    with pytest.raises(RuntimeError, match="1 completed"):
        backend.execute("10", False)
    assert capsys.readouterr().out.count("modification dates of") == 1
    assert events.count("notify") == 1, "Do not continue after partial failure"


def test_repeated_raise_checks_nonzero_anchors_before_each_undo_step(monkeypatch):
    backend, layer, events, _ = setup(monkeypatch)
    layer.metricsLeft = "=H"
    pin = layer.anchors[0]
    pin.name, pin.point = "bottom", C.QPointF(0, 0)

    def update():
        dx = 0 if events.count("notify") else 10
        for node in layer.shapes[0].contours[0].nodes():
            node.position = (node.position.x() + dx, node.position.y())
        pin.point = C.QPointF(dx, 0)

    layer.update = update
    with pytest.raises(RuntimeError, match="bottom moved to 0, 0.*Undo"):
        backend.execute("10", False)
    assert events.count("notify") == 2


@pytest.mark.parametrize("drift", ["", "anchor", "flags", "note", "origin"])
def test_raise_when_link_repositions_layer_then_only_translation_allowed(
    monkeypatch, drift
):
    backend, layer, events, _ = setup(monkeypatch, repeated=False)
    layer.metricsLeft = "=H"
    pin = layer.anchors[0]
    pin.name, pin.point = "bottom", C.QPointF(-10 if drift == "origin" else 90, 0)

    def update():
        nodes = layer.shapes[0].contours[0].nodes()
        for node in nodes:
            node.position = (node.position.x() + 10, node.position.y())
        pin.point = C.QPointF(pin.point.x() + 10, 1 if drift == "anchor" else 0)
        layer.advanceWidth += 10
        if drift == "flags":
            nodes[0].nodeState = 0
        if drift == "note":
            layer.note = "unrelated edit"
        return True

    layer.update = update
    if drift:
        message = "bottom moved to 0, 0.*Undo" if drift == "origin" else "Undo"
        with pytest.raises(RuntimeError, match=message):
            backend.execute("10", False)
    else:
        result = backend.execute("10", False)
        assert result["linked"] == {"A": ("=H",)}
        assert layer.shapes[0].contours[0].nodes()[1].position == C.QPointF(14, 530)
    assert events.count("notify") == 1


def test_execute_when_selection_is_read_again_then_font_is_scanned_once(monkeypatch):
    """Finding R17-3: rereads for each glyph must not scan the whole font again."""
    from fontlabapp.core import scripting

    backend, layer, events, doc = setup(monkeypatch)
    scans = []
    legacy = type("Font", (), {"__len__": lambda s: 1, "__getitem__": lambda s, n: NS(name="A")})()
    fl = NS(fl=NS(font=legacy, Selected=lambda index: scans.append(index) or True))
    monkeypatch.setattr(scripting, "_native", lambda name: fl)
    monkeypatch.setattr(scripting, "current_package", lambda *a: doc.package)

    def selected(all_layers, deadline):
        names = scripting.names_font_window_selection(deadline=deadline)
        return doc, tuple((layer.glyph, layer) for _ in names)

    monkeypatch.setattr(api, "selected", selected)
    assert backend.execute("10", False)["nodes"] == 1
    assert events.count("notify") == 1 and scans == [0]
    assert scripting._selection_reads is None
