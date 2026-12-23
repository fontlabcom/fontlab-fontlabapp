# this_file: tests/test_fontui_ttext_model.py
"""TText model: line notation, masters per line and glyph, kerning, layout and selection."""

from types import SimpleNamespace

import pytest
from _tmetrics_fakes import TwoLayerFont

from fontlabapp.fontui.ttext_model import (
    MARGIN,
    Line,
    TextStyle,
    TTextModel,
    parse_line,
)

KNOWN = ["Bold", "Bold Condensed", "Regular"]


def model(*lines, font=None, **settings):
    made = TTextModel(font or TwoLayerFont())
    for key, value in settings.items():
        made.settings = made.settings.__class__(**{key: value})
    made.set_lines(lines)
    return made


@pytest.mark.parametrize(
    ("text", "runs"),
    [
        ("AV", [(None, False, ["A", "V"])]),
        ("/A /V", [(None, True, ["A", "V"])]),
        ("/A/V", [(None, True, ["A", "V"])]),
        ("A/V.sc A", [(None, False, ["A"]), (None, True, ["V.sc"]), (None, False, ["A"])]),
        ("/A@Bold/V", [("Bold", True, ["A"]), (None, True, ["V"])]),
        ("/A@Bold Condensed V", [("Bold Condensed", True, ["A"]), (None, False, ["V"])]),
        ("/A@New V", [("New", True, ["A"]), (None, False, ["V"])]),
        ("a//b", [(None, False, ["a", "/", "b"])]),
        ("a/", [(None, False, ["a", "/"])]),
        ("", []),
    ],
)
def test_parse_when_mixed_notation_then_runs(text, runs):
    assert parse_line(Line(text), KNOWN) == runs


def test_parse_when_layer_per_glyph_then_text_notation_wins():
    line = Line("A/V@Bold A", layer="Regular", layers=("Bold", "Regular"))
    assert [r[0] for r in parse_line(line, KNOWN)] == ["Bold", "Bold", "Regular"]


def test_line_when_other_master_then_its_width_and_outline():
    made = model(Line("A"), Line("A", layer="Bold"))
    first, second = made.placed
    assert (first.cell.width, second.cell.width) == (600, 700)
    assert first.key != second.key
    assert made.outline(first).bounds != made.outline(second).bounds


def test_glyph_when_master_changes_in_line_then_no_kerning_there():
    font = TwoLayerFont()
    plain = model("AV", font=font)
    mixed = model("/A/V@Bold", font=font)
    assert plain.placed[0].cell.kern == -80
    assert mixed.placed[0].cell.kern == 0
    assert mixed.placed[1].x == mixed.placed[0].cell.width
    assert [p.layer for p in mixed.placed] == [None, "Bold"]


def test_character_when_beside_name_then_still_kerned():
    made = model("A/V")
    assert [p.name for p in made.placed] == ["A", "V"]
    assert made.placed[0].cell.kern == -80


def test_layer_when_unknown_then_status_names_it():
    assert "Layer Heavy is not in this font" in model("/A@Heavy").status


def test_layout_when_one_line_then_grows_with_the_pane():
    made = model("AV")
    small, large = made.layout(900, 100), made.layout(900, 300)
    assert large.scale > small.scale * 2
    assert len(large.baselines) == 1
    assert all(MARGIN <= x < 900 for x, _ in large.origins)


@pytest.mark.parametrize(("height", "fits"), [(1000.0, True), (9000.0, False)])
def test_layout_when_tall_accent_then_room_for_it_but_not_for_a_stray_contour(
    monkeypatch, height, fits
):
    outline = SimpleNamespace(bounds=(0.0, 0.0, 500.0, height))
    monkeypatch.setattr(TTextModel, "outline", lambda self, item: outline)
    made = model("A")
    shown = made.layout(900, 200)
    ink_top = shown.baselines[0] - height * shown.scale
    assert (ink_top >= 0) is fits
    assert made.top <= made.metrics.top + 0.35 * made.metrics.upm
    assert shown.scale * (made.top - made.bottom) == pytest.approx(200 - 2 * MARGIN)


def test_layout_when_long_text_then_breaks_and_fits():
    made = model("AV" * 60)
    placed = made.layout(600, 300)
    assert len(placed.baselines) > 1
    assert placed.height == 300
    right = max(
        x + item.span * placed.scale
        for item, (x, _) in zip(made.placed, placed.origins, strict=True)
    )
    assert right <= 600 - MARGIN + 0.5


def test_layout_when_lines_then_each_starts_a_row():
    made = model(Line("A"), Line("A", layer="Bold"), Line("V"))
    placed = made.layout(600, 300)
    assert placed.row_lines == (0, 1, 2)
    assert len({y for _, y in placed.origins}) == 3


def test_layout_when_too_much_text_then_scrolls_at_readable_size():
    placed = model("AV" * 900).layout(300, 100)
    assert placed.scale * 1000 == pytest.approx(24)
    assert placed.height > 100


def test_layout_when_fixed_size_then_used():
    assert model("AV").layout(600, 300, size=48).scale == pytest.approx(0.048)


def test_layout_when_rtl_then_first_glyph_at_the_right():
    made = model("AV", direction="rtl")
    placed = made.layout(600, 200)
    order = [made.placed[i].name for i in range(2)]
    assert order == ["V", "A"]
    assert placed.origins[1][0] > placed.origins[0][0]


def test_select_when_hit_and_keys_then_moves():
    made = model("AV")
    placed = made.layout(600, 200)
    x, y = placed.origins[1]
    assert made.item_at(placed, x + 5, y - 5) == 1
    assert made.item_at(placed, 599, y - 5) is None
    made.move("home")
    assert made.selected == 0
    made.move("right")
    assert made.selected == 1
    assert made.find_pair("A", "V") == 1
    assert made.find_pair("V", "A") is None


def test_empty_when_no_text_or_font_then_no_error():
    assert model("").placed == ()
    assert model("").layout(100, 100).origins == ()
    made = TTextModel(None)
    made.set_lines(["A"])
    assert made.status == "No font"
    assert not made.move("left")


def test_slash_when_doubled_then_drawn_and_not_read_as_a_name():
    font = TwoLayerFont()
    font.ufo.newGlyph("slash").unicode = 0x2F
    made = model("//A", "A//V", font=font)
    assert [item.name for item in made.placed] == ["slash", "A", "A", "slash", "V"]


@pytest.mark.parametrize(
    ("text", "rtl"), [("AV", False), ("1 \u05d0V", True), ("V\u05d0", False), ("/A", False)]
)
def test_direction_when_not_set_then_first_strong_character_decides(text, rtl):
    made = model(text)
    assert made._rtl == (rtl,)
    made.fixed_direction = True
    made.reshape()
    assert made._rtl == (False,), "a script that set the direction wins"


def test_direction_when_lines_differ_then_each_line_has_its_own():
    font = TwoLayerFont()
    for name, code in (("alef-hb", 0x5D0), ("space", 0x20)):
        font.ufo.newGlyph(name).unicode = code
    made = model("\u05d0", "AV", "\u05d0 AV A", font=font)
    assert made._rtl == (True, False, True)
    assert [i.name for i in made.placed if i.line == 1] == ["A", "V"]
    names = [i.name for i in made.placed if i.line == 2]
    assert names[:4] == ["A", "V", "space", "A"], "Latin words keep their order"
    assert names[-1] == "alef-hb", "and stand at the left of the Hebrew before them"


def test_layout_when_many_lines_then_the_direction_is_found_once_per_line(monkeypatch):
    from fontlabapp.fontui import ttext_model

    calls, real = [], ttext_model._starts_rtl
    monkeypatch.setattr(ttext_model, "_starts_rtl", lambda line: calls.append(1) or real(line))
    made = model(*["/A"] * 30)
    for _ in range(3):
        made.layout(400, 300)
    made.find_pair("A", "V")
    assert len(calls) == 30


def test_font_when_old_one_is_closed_then_another_can_be_shown():
    made = model("AV")

    def closed():
        raise RuntimeError("Font document has been closed")

    made._reads[None].reset = closed
    with pytest.raises(RuntimeError):
        made.forget()
    made.reshape()
    made._reads[None].reset = closed
    new = TwoLayerFont()
    made.set_font(new)
    made.reshape()
    assert made.font is new and [i.name for i in made.placed] == ["A", "V"]


def test_home_and_end_when_rtl_lines_then_first_and_last_read_glyph():
    made = model("AV", "AAV", direction="rtl")
    made.move("home")
    assert (made.selected_item().line, made.selected_item().name) == (0, "A")
    assert made.selected == 1
    made.move("end")
    assert (made.selected_item().line, made.selected) == (1, 2)


def test_reshape_when_fontlab_has_another_master_then_font_read_again(monkeypatch):
    font = TwoLayerFont()
    made = model("A", font=font)
    old, count = made._reads[None], made.generation
    made.reshape()
    assert made._reads[None] is old and made.generation == count
    monkeypatch.setattr(type(old), "master_changed", lambda self: self is old)
    made.reshape()
    assert made._reads[None] is not old and made.generation == count + 1


@pytest.mark.parametrize("bad", [{"fill": "red"}, {"outline": "x"}, {"opacity": 2}])
def test_style_when_unknown_value_then_refused(bad):
    with pytest.raises(ValueError):
        TextStyle(**bad)


def test_wrap_when_words_then_breaks_after_a_space():
    from fontlabapp.fontui.ttext_model import _wrap

    spaces = [False, False, True, False, False, True]
    assert _wrap([1, 1, 1, 1, 1, 1], 4, spaces) == [0, 0, 0, 1, 1, 1]
    assert _wrap([1, 1, 1], 2, [False, False, True]) == [0, 0, 0]
    assert _wrap([5, 5, 5], 7) == [0, 1, 2]
    assert _wrap([9], 2) == [0]
