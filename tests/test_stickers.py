# this_file: tests/test_stickers.py
"""Delete Stickers checks for the Start From Scratch checklist backend."""

from types import SimpleNamespace as NS

import pytest

import fontlabapp.core.history.glyphs as history
from fontlabapp.core import scripting
from fontlabapp.masters.layers import stickers


def shape(number, kind=4):
    return NS(id=number, shapeType=kind, shapeData=NS(), isComponent=False)


def layer(number, name, *, mask=False, locked=False, auto=False):
    shapes = [shape(number * 10), shape(number * 10 + 1, 1), shape(number * 10 + 2, 8)]
    return NS(
        name=name,
        id=number,
        shapes=shapes,
        removeShape=shapes.remove,
        isMaskLayer=mask,
        isLocked=locked,
        autoLayer=auto,
        changed=lambda: None,
        getMaskLayer=lambda create: None,
        checkInitHistoryState=lambda flag: None,
    )


@pytest.fixture
def font(monkeypatch):
    a = NS(
        name="A",
        id=11,
        isNull=False,
        checkInitHistoryState=lambda flag: None,
        layers=[layer(1, "Regular"), layer(2, "Bold"), layer(3, "Light@ backup")],
    )
    auto = NS(
        name="Aacute", id=12, isNull=False, layers=[layer(4, "Regular", auto=True)]
    )
    auto.layers[0].shapes.append(
        NS(isComponent=True, shapeData=NS(componentGlyph="A"), shapeType=2)
    )
    glyphs = {"A": a, "Aacute": auto}
    package = NS(
        id=42,
        isNull=False,
        masters=["Regular", "Bold"],
        findName=glyphs.get,
        fgPackage=NS(glyphs=[NS(name=name) for name in glyphs]),
    )
    calls = []
    items = NS(notifyChangesApplied=lambda *args: calls.append(args))
    native = NS(
        ShapeType={" ShapeSticker ": 4},
        flItems=lambda: items,
        flGlyph=NS(updatedFgGlyphs=lambda: ()),
        flWorkspace=NS(instance=lambda: NS(currentPackage=package)),
    )
    qt = NS(QtCore=NS(QDateTime=NS(currentDateTimeUtc=lambda: 123)))
    for module in (history, scripting, stickers):
        monkeypatch.setattr(
            module, "_native", {"fontlab": native, "PythonQt": qt}.__getitem__
        )
    return NS(package=package, calls=calls, a=a, items=items, native=native)


@pytest.mark.parametrize("masters_only,expected", [(False, 3), (True, 2)])
def test_sticker_scope_preserves_images_and_outlines_on_auto_bases(
    font, masters_only, expected
):
    plan = stickers.preview(font.package, ["A", "A"], masters_only)
    assert len(plan.rows) == expected
    assert plan.rows[0].cells == ("A", "Regular", "1", "Delete")
    assert stickers.remove(plan) == {
        "pending_note": "",
        "pending_updates": (),
        "stickers": expected,
        "layers": expected,
    }
    for i, item in enumerate(font.a.layers):
        assert [s.shapeType for s in item.shapes] == (
            [1, 8] if i < expected else [4, 1, 8]
        )
    assert len(font.calls) == 1 and font.calls[0][-1] is True


def test_masks_and_protected_layers_show_their_own_counts(font):
    regular, bold, backup = font.a.layers
    backup.isLocked = True
    mask = layer(5, "mask.Bold", mask=True)
    bold.getMaskLayer = lambda create: mask
    font.a.layers.append(mask)
    embedded = layer(1, "Regular", mask=True)
    embedded.isGeometryView, embedded.ownerLayer = True, regular
    embedded.shapes[:] = [shape(90), shape(91)]
    regular.getMaskLayer = lambda create: embedded if embedded.shapes else None
    plan = stickers.preview(font.package, ["A", "Aacute"], False)
    assert [row.cells for row in plan.rows] == [
        ("A", "Regular", "1", "Delete"),
        ("A", "Regular (background)", "2", "Delete"),
        ("A", "Bold", "1", "Delete"),
        ("A", "Light@ backup", "1", "locked layer"),
        ("A", "mask.Bold", "1", "Delete"),
        ("Aacute", "Regular", "1", "has auto layers"),
    ]
    result = stickers.remove(plan)
    assert (result["stickers"], result["layers"]) == (5, 4)
    assert not embedded.shapes and [s.shapeType for s in mask.shapes] == [1, 8]
    assert len(backup.shapes) == 3
    assert sum(item is regular for item in font.calls[0][1]) == 1


def test_locked_mask_owner_and_auto_owner_are_kept_without_history(font):
    owner = layer(1, "Regular", locked=True)
    mask = layer(2, "mask.Regular", mask=True)
    owner.getMaskLayer = lambda create: mask
    font.a.layers = [owner, mask]
    plan = stickers.preview(font.package, ["A", "Aacute"], False)
    assert len(plan.rows) == 3 and all(row.note for row in plan.rows)
    assert stickers.remove(plan)["stickers"] == 0
    assert not font.calls


@pytest.mark.parametrize("change", ["new", "replacement", "locked", "glyph", "font"])
def test_confirmation_rechecks_preview_before_deleting(font, change):
    plan = stickers.preview(font.package, ["A"], False)
    regular = font.a.layers[0]
    if change == "new":
        regular.shapes.append(shape(94))
    elif change == "replacement":
        regular.shapes[0] = shape(94)
    elif change == "locked":
        regular.isLocked = True
    elif change == "glyph":
        font.a.id += 1
    else:
        font.package.id += 1
    with pytest.raises(ValueError, match="changed"):
        stickers.remove(plan)
    assert not font.calls and len(regular.shapes) >= 3


def test_read_back_after_notification_catches_unstored_removal(font):
    plan = stickers.preview(font.package, ["A"], True)
    font.items.notifyChangesApplied = lambda *args: font.a.layers.__setitem__(
        0, layer(1, "Regular")
    )
    with pytest.raises(RuntimeError, match="Undo"):
        stickers.remove(plan)


def test_whole_font_rechecks_new_glyphs_after_confirmation(font):
    plan = stickers.preview(font.package, None, False)
    assert [row.glyph for row in plan.rows] == ["A", "A", "A", "Aacute"]
    b = NS(name="B", id=21, isNull=False, layers=[layer(9, "Regular")])
    font.package.fgPackage.glyphs.append(NS(name="B"))
    font.package.findName = {
        "A": font.a,
        "Aacute": font.package.findName("Aacute"),
        "B": b,
    }.get
    with pytest.raises(ValueError, match="changed"):
        stickers.remove(plan)
    assert not font.calls


@pytest.mark.parametrize(
    "kind,expected",
    [("ShapeSticker", True), (" ShapeSticker ", True), (4, True), ("ShapeOutline", False), (1, False)],
)  # fmt: skip
def test_is_sticker_when_kind_is_text_or_number_then_both_forms_match(
    font, kind, expected
):
    assert stickers.is_sticker(shape(1, kind)) is expected


def test_preview_when_shape_type_is_text_then_sticker_is_found(font):
    font.native.ShapeType.clear()  # the text form needs no enum
    names = {4: "ShapeSticker", 1: "ShapeOutline", 8: "ShapeImage"}
    for item in font.package.findName("A").layers:
        for s in item.shapes:
            s.shapeType = names[s.shapeType]
    (row,) = [r for r in stickers.preview(font.package, ["A"], True).rows if r.layer == "Regular"]  # fmt: skip
    assert row.stickers == (10,)


def test_missing_sticker_enum_refuses_to_guess(font):
    font.native.ShapeType.clear()
    with pytest.raises(ValueError, match="ShapeSticker"):
        stickers.preview(font.package, ["A"], True)
    assert not font.calls
