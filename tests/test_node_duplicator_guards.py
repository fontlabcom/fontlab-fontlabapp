# this_file: tests/test_node_duplicator_guards.py
"""Current writer safety rules over the actual literal Node Duplicator boundary."""

from types import SimpleNamespace as NS
from time import monotonic

import pytest

from test_node_duplicator_native import Point, host
from fontlabapp.contours.nodes.duplicator.native import capture, execute
from fontlabapp.contours.nodes.duplicator._write import WriteError


@pytest.mark.parametrize("mode", ["current", "all", "handles"])
def test_execute_when_updates_pending_then_discloses_once_without_refusal_or_clear(
    mode,
):
    owned, native, qt, notifications, contour, provider, selected = host(mode)
    reads = []
    native.flGlyph.updatedFgGlyphs = lambda: reads.append(True) or [919, 920]
    result = execute(mode, native=native, qt=qt, provider=provider, report=False)
    assert result["pending_updates"] == (919, 920)
    assert "modification dates of" in result["pending_note"]
    assert len(reads) == 1, (
        "Read the native queue once, without clearing or draining it"
    )
    assert result["inserted"] == (3 if mode == "handles" else 1)
    assert len(notifications) == 1


def canvas_host():
    owned, native, qt, notifications, contour, provider, selected = host("all")
    other, *_ = host("all")
    first, layer = owned.bound[30]
    second, other_layer = other.bound[30]
    second.id, second.name, other_layer.id = 41, "b", 31
    first.isNull = second.isNull = False
    other_layer.shapes[0].id = 72
    other_layer.shapes[0].shapeData.id = 73
    other_layer.shapes[0].contours[0].id = 21
    package = first.package
    second.package = package
    package.findName = lambda name: {"a": first, "b": second}[name]
    native.CurrentFont = lambda: NS(id=60, glyphs=[NS(name="a"), NS(name="b")])
    canvas = NS(
        isNull=False,
        selectedNodes=lambda: [NS(node=contour.nodes()[0])],
        selection=lambda: [],
        textBlocks=lambda: [
            NS(glyphsCount=lambda: 1, getGlyphAt=lambda index: NS(glyph=first))
        ],
    )
    native.flWorkspace.instance().getActiveCanvas = lambda: canvas
    selected.context, selected.carriers = (50, "Regular", "editor", 1), (canvas,)
    selected.occurrences += (
        NS(
            package=package,
            glyph=second,
            layer=other_layer,
            package_id=50,
            glyph_id=41,
            layer_id=31,
            block_id=0,
            index=1,
        ),
    )
    return owned, native, qt, notifications, contour, provider, first, second


def test_execute_when_canvas_omits_one_owner_then_refuses_before_cloning_or_history(
    monkeypatch,
):
    owned, native, qt, notifications, contour, provider, first, second = canvas_host()
    contour.nodes()[0].clone = lambda: pytest.fail(
        "Unsafe scope must be refused before staging"
    )
    with pytest.raises(ValueError, match="Font window"):
        execute("all", native=native, qt=qt, provider=provider, report=False)
    assert not notifications and first.events == second.events == []
    assert len(contour.nodes()) == 1


def test_execute_when_all_owners_in_canvas_then_complete_original_scope_is_allowed():
    owned, native, qt, notifications, contour, provider, first, second = canvas_host()
    canvas = native.flWorkspace.instance().getActiveCanvas()
    canvas.textBlocks = lambda: [
        NS(
            glyphsCount=lambda: 2,
            getGlyphAt=lambda index: NS(glyph=[first, second][index]),
        )
    ]
    result = execute("all", native=native, qt=qt, provider=provider, report=False)
    assert result["inserted"] == 2 and len(notifications) == 1


@pytest.mark.parametrize("protected", ["layer", "shape", "generated-lock", "auto"])
def test_all_skips_protected_owners_without_notifying_them(protected):
    _, native, qt, calls, contour, provider, first, second = canvas_host()
    layer = second.layers[0]
    layer.isLocked = protected == "layer"
    layer.autoLayer = protected == "auto"
    layer.shapes[0].contentLocked = protected in ("shape", "generated-lock")
    if layer.autoLayer or protected == "generated-lock":
        layer.shapes[0].shapeData.builder = NS(isNull=False)
    result = execute("all", native=native, qt=qt, provider=provider, report=False)
    assert "b/Regular" in result["skipped_layers"]
    assert len(contour.nodes()) == 2 and len(calls) == 1
    assert not layer.events and not second.events and first.events


@pytest.mark.parametrize("auto", [False, True])
def test_all_keeps_protected_reference_and_rejects_stale_preview(auto):
    _, native, qt, calls, contour, provider, first, second = canvas_host()
    canvas = native.flWorkspace.instance().getActiveCanvas()
    canvas.textBlocks = lambda: [
        NS(glyphsCount=lambda: 2, getGlyphAt=lambda i: NS(glyph=[first, second][i]))
    ]
    second.layers[0].shapes[0].contours[0].nodes()[0].nodeState &= ~32
    expected = capture("all", monotonic() + 2, native, provider)
    first.layers[0].isLocked = not auto
    first.layers[0].autoLayer = auto
    if auto:
        first.layers[0].shapes[0].shapeData.builder = NS(isNull=False)
    with pytest.raises(ValueError, match="preview changed"):
        execute("all", native=native, qt=qt, provider=provider, expected=expected)
    assert not calls
    result = execute("all", native=native, qt=qt, provider=provider, report=False)
    assert result["skipped_layers"] == ("a/Regular",)
    assert len(contour.nodes()) == 1 and not first.events
    assert result["inserted"] == 1 and second.events and len(calls) == 1


@pytest.mark.parametrize("mode", ["current", "handles", "all"])
@pytest.mark.parametrize("component", [False, True])
def test_execute_when_unrelated_shape_locked_then_only_duplicate_selected_path(
    mode, component
):
    owned, native, qt, calls, contour, provider, _ = host(mode)
    layer = owned.bound[30][1]
    other, _, _, _, untouched, *_ = host(mode)
    shape = other.bound[30][1].shapes[0]
    shape.id, shape.shapeData.id, untouched.id = 72, 73, 21
    shape.isComponent, shape.shapeData.componentGlyph = component, "base"
    untouched.nodes()[0].nodeState &= ~32
    layer.shapes.append(shape)
    expected = capture(mode, monotonic() + 2, native, provider)
    shape.contentLocked = True
    shape.shapeData.note = "unrelated edit"
    untouched.nodes()[0].position = Point(22, 33)
    if component:
        untouched.id += 1
        untouched.nodes()[0].id += 1000
    result = execute(
        mode, native=native, qt=qt, provider=provider, expected=expected, report=False
    )
    assert not result["skipped_layers"] and len(calls) == 1
    assert len(contour.nodes()) == (4 if mode == "handles" else 2)
    assert len(untouched.nodes()) == 1
    assert untouched.nodes()[0].position.x() == 22


@pytest.mark.parametrize("change", ["position", "owner"])
def test_preview_still_checks_the_actual_duplicate_owner(change):
    owned, native, qt, calls, contour, provider, _ = host()
    expected = capture("current", monotonic() + 2, native, provider)
    if change == "position":
        contour.nodes()[0].position = Point(22, 33)
    else:
        owned.bound[30][1].shapes[0].id += 1
    with pytest.raises(ValueError, match="preview changed"):
        execute("current", native=native, qt=qt, provider=provider, expected=expected)
    assert not calls and len(contour.nodes()) == 1


@pytest.mark.parametrize("mode", ["current", "handles", "all"])
def test_execute_when_selected_shape_locked_then_no_history(mode):
    owned, native, qt, calls, contour, provider, _ = host(mode)
    owned.bound[30][1].shapes[0].contentLocked = True
    with pytest.raises(ValueError, match="a/Regular"):
        execute(mode, native=native, qt=qt, provider=provider, report=False)
    assert len(contour.nodes()) == 1 and not calls


def test_all_when_index_absent_from_locked_shape_then_skip_index_only():
    _, native, qt, calls, contour, provider, _, second = canvas_host()
    shape = second.layers[0].shapes[0]
    shape.contentLocked = True
    shape.contours[0].row.clear()
    result = execute("all", native=native, qt=qt, provider=provider, report=False)
    assert not result["skipped_layers"]
    assert result["skipped_labels"] == (("b", "Regular", 0, 0),)
    assert len(contour.nodes()) == 2 and len(calls) == 1 and not second.events


@pytest.mark.parametrize("mode", ["current", "handles", "all"])
def test_when_all_targets_protected_then_refuse_with_names(mode):
    _, native, qt, calls, contour, provider, first, second = canvas_host()
    first.layers[0].isLocked = second.layers[0].isLocked = True
    with pytest.raises(ValueError, match="a/Regular") as error:
        execute(mode, native=native, qt=qt, provider=provider, report=False)
    assert ("b/Regular" in str(error.value)) == (mode == "all")
    assert len(contour.nodes()) == 1 and not calls


@pytest.mark.parametrize("field", ["layer_note", "shape_name", "shape_note"])
def test_execute_when_captured_metadata_changes_during_insert_then_never_returns_success(
    field,
):
    owned, native, qt, notifications, contour, provider, selected = host()
    layer = owned.bound[30][1]
    original = contour.insert

    def corrupt(index, node):
        original(index, node)
        if field == "layer_note":
            layer.note = "unexpected owned change"
        else:
            setattr(
                layer.shapes[0].shapeData,
                "name" if field == "shape_name" else "note",
                "unexpected",
            )

    contour.insert = corrupt
    with pytest.raises(WriteError, match="metadata"):
        execute("current", native=native, qt=qt, provider=provider, report=False)
    assert len(notifications) == 1, (
        "A late failure retains the completed Undo notification"
    )


def test_execute_when_invalid_profile_then_refuses_before_any_native_access():
    class Forbidden:
        def __getattr__(self, name):
            pytest.fail("Invalid profile must not read native state")

    with pytest.raises(ValueError, match="profile"):
        execute("invalid", native=Forbidden(), qt=Forbidden(), report=False)


def test_execute_when_undo_leaves_users_out_then_result_names_them(monkeypatch):
    from fontlabapp.contours.nodes.duplicator import native as api

    owned, native, qt, _calls, _contour, provider, _selected = host("current")
    glyph, layer = owned.bound[30]
    asked = []
    monkeypatch.setattr(api.history, "_left_out", lambda *args: asked.append(args) or ["left"])
    monkeypatch.setattr(api.history, "_undo_note", lambda left: "Undo note." if left == ["left"] and _calls else "")
    result = execute("current", native=native, qt=qt, provider=provider, report=False)
    assert result["undo_note"] == "Undo note."
    assert asked[0][:2] == ([layer], [glyph])


@pytest.mark.parametrize("mode", ["current", "handles", "all"])
@pytest.mark.parametrize("mask", [False, True])
def test_execute_when_embedded_background_replaces_preview_then_no_history(mode, mask):
    from copy import deepcopy
    from fontlabapp.masters.layers.selection import LayerOccurrence

    owned, native, qt, calls, contour, provider, selected = host(mode)
    glyph, layer = owned.bound[30]
    expected = capture(mode, monotonic() + 2, native, provider)
    background = deepcopy(layer)
    background.isGeometryView = True
    background.isMaskLayer = mask
    selected.occurrences = (LayerOccurrence(glyph.package, glyph, background, 0, 0),)
    with pytest.raises(ValueError, match="foreground|preview changed"):
        execute(mode, native=native, qt=qt, provider=provider, expected=expected)
    assert not calls and not glyph.events and not layer.events and not background.events
    assert len(contour.nodes()) == 1
    if mode == "all":
        with pytest.raises(ValueError, match="foreground"):
            capture(mode, monotonic() + 2, native, provider)
    else:
        expected = capture(mode, monotonic() + 2, native, provider)
        execute(mode, native=native, qt=qt, provider=provider, expected=expected)
        assert len(contour.nodes()) == 1 and not layer.events
        assert len(background.shapes[0].contours[0].nodes()) > 1
