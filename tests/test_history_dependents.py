# this_file: tests/test_history_dependents.py
"""Undo restores glyphs that FontLab shifts because of a linked sidebearing.

``Font`` models what the FontLab source does and what was measured on 9.2.9835
(Issue 280, T57): before a step is recorded, a linked left side moves its glyph
and moves the components of that glyph in all other glyphs the opposite way.
Only the notified objects get a record. Undo restores the records and then
runs the same metrics pass. The model does not prove native behaviour.
"""

from types import SimpleNamespace as NS

import pytest

import fontlabapp.core.history.glyphs as history
from fontlabapp.core.history import _dependents


class Transform:
    def __init__(self, x):
        self.x = x

    m11 = m22 = lambda self: 1
    m12 = m21 = dy = lambda self: 0
    dx = lambda self: self.x


class Layer:
    """One outline node (own glyphs) or components; ``left`` links the left side to a glyph."""

    def __init__(self, font, name, x=None, components=(), left="", auto=False):
        self.font, self.owner, self.name, self.metricsLeft = font, name, "Regular", left
        self.id, self.autoLayer, self.anchors, self.advanceWidth = f"{name}/R", auto, (), 500
        self.states, self.number = {}, 0
        node = [] if x is None else [NS(x=x, y=0)]
        self.nodes = node
        self.shapes = [NS(isComponent=False, transform=Transform(0), contours=[NS(nodes=node)])] if node else []
        self.shapes += [
            NS(isComponent=True, transform=Transform(dx), shapeData=NS(componentGlyph=base)) for base, dx in components
        ]

    @property
    def hasHistoryStates(self):
        return bool(self.states)

    def currentHistoryState(self):
        return self.number

    def parts(self):
        return [s for s in self.shapes if s.isComponent]

    def read(self):
        return self.advanceWidth, tuple(n.x for n in self.nodes), tuple(s.transform.x for s in self.parts())

    def restore(self, number):
        known = [n for n in self.states if n <= number]
        if not known:
            return
        self.number = max(known)
        self.advanceWidth, xs, offsets = self.states[self.number]
        for node, x in zip(self.nodes, xs, strict=True):
            node.x = x
        for shape, x in zip(self.parts(), offsets, strict=True):
            shape.transform = Transform(x)

    def checkInitHistoryState(self, _):
        if not self.states:
            self.states[0] = self.read()


class Font:
    def __init__(self, id=7):
        self.glyphs, self.step, self.titles, self.id = {}, 0, [], id
        self.flGlyph = NS(updatedFgGlyphs=lambda: ())

    def add(self, name, *args, **kw):
        layer = Layer(self, name, *args, **kw)
        self.glyphs[name] = NS(
            name=name, layers=[layer], package=self, isNull=False, checkInitHistoryState=lambda _: None,
            currentHistoryState=layer.currentHistoryState, lastModified=None,
        )  # fmt: skip
        layer.glyph = self.glyphs[name]
        return layer

    def findName(self, name):
        return self.glyphs.get(name)

    def layer(self, name):
        return self.glyphs[name].layers[0]

    def left(self, name):
        """The left side as FontLab measures it: own outline and components."""
        layer = self.layer(name)
        sides = [node.x for node in layer.nodes]
        sides += [s.transform.x + self.left(s.shapeData.componentGlyph) for s in layer.parts()
                  if s.shapeData.componentGlyph in self.glyphs]  # fmt: skip
        return min(sides)

    def flItems(self):
        return self

    def metrics(self):
        """Links in their order; each shift moves the components of all users back (``applyNewData``)."""

        def depth(name):
            layer = self.layer(name)
            needs = {s.shapeData.componentGlyph for s in layer.parts()} | {layer.metricsLeft.lstrip("=")}
            return max((1 + depth(need) for need in needs if need in self.glyphs), default=0)

        for name in sorted(self.glyphs, key=depth):
            layer = self.layer(name)
            link = layer.metricsLeft.lstrip("=")
            shift = self.left(link) - self.left(name) if link else 0
            if not shift:
                continue
            layer.advanceWidth += shift
            for node in layer.nodes:
                node.x += shift
            for part in layer.parts():
                part.transform = Transform(part.transform.x + shift)
            for glyph in self.glyphs.values():
                for part in glyph.layers[0].parts():
                    if part.shapeData.componentGlyph == name:
                        part.transform = Transform(part.transform.x - shift)

    def notifyChangesApplied(self, title, items):
        self.metrics()
        self.step += 1
        self.titles.append(title)
        for layer in (i for i in items if isinstance(i, Layer)):
            layer.checkInitHistoryState(0)
            layer.states[self.step] = layer.read()
            layer.number = self.step

    def go(self, step):
        self.step = step
        for glyph in self.glyphs.values():
            glyph.layers[0].restore(step)
        self.metrics()

    def read(self):
        return {name: glyph.layers[0].read() for name, glyph in self.glyphs.items()}

    def slant(self, *names, facts=None, by=60, operation="geometry"):
        layers = [self.layer(name) for name in names]

        def mutate():
            for layer in layers:
                for node in layer.nodes:
                    node.x += by

        users = facts or history.auto_facts(
            (n, g.layers[0].autoLayer, tuple(s.shapeData.componentGlyph for s in g.layers[0].parts()))
            for n, g in self.glyphs.items()
        )
        return history.commit(
            "Slant", layers, [self.glyphs[n] for n in names], mutate, operation=operation, facts=users,
            allow_bases=True, native=self, stamp="now",
        )  # fmt: skip


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(_dependents, "_recorded", {})


def build(id=7):
    font = Font(id)
    font.add("o", 40)
    font.add("jbottom", 30)
    font.add("j", 30, left="jbottom")
    font.add("e", 40, left="=o")
    font.add("eogonek", 200, [("e", -86)])
    font.add("eogonekacute", None, [("eogonek", 0)])
    font.add("lj", None, [("l", 0), ("j", 904)])
    font.add("cent", 40, [("c", 0)], left="c")
    font.add("c", 40, left="=o")
    font.add("cents", None, [("cent", 10)])
    font.add("n", 60)
    font.add("ntilde", None, [("n", 0)])
    font.add("idotless", 40)
    font.add("i", None, [("idotless", 0)])
    font.add("iogonek", 40, left="=i")
    font.add("ij", None, [("i", 0), ("iogonek", 250)])
    return font


@pytest.fixture
def font():
    return build()


def show(font, *glyphs):
    """Put ``glyphs`` in the active Glyph window."""
    block = NS(glyphsCount=lambda: len(glyphs), getGlyphAt=lambda i: NS(glyph=glyphs[i]))
    canvas = NS(isNull=False, textBlocks=lambda: [block])
    font.flWorkspace = NS(instance=lambda: NS(getActiveCanvas=lambda: canvas))


@pytest.mark.parametrize(
    ("names", "others"),
    [
        (["j"], ["lj"]),
        (["c"], ["cent", "cents"]),
        (["o", "eogonek"], ["e"]),
        (["idotless", "ij"], ["iogonek"]),  # the link leads to a composite of the edited glyph
        (["n"], []),
        (["o"], []),
    ],
)
def test_commit_when_linked_side_moves_then_undo_and_redo_restore_every_glyph(font, names, others):
    before = font.read()
    font.slant(*names)
    after = font.read()
    assert before != after
    font.go(0)
    assert font.read() == before
    font.go(1)
    assert font.read() == after
    assert font.titles == ["Slant"], "no extra step for glyphs without records"
    assert [n for n in font.glyphs if font.layer(n).states and n not in names] == sorted(others, key=list(font.glyphs).index)


def test_commit_when_repeated_after_undo_then_no_before_step(font):
    before = font.read()
    for _ in range(3):
        font.slant("j")
        font.go(font.step - 1)
        assert font.read() == before
    font.slant("j")
    font.slant("j")
    assert set(font.titles) == {"Slant"}


def test_commit_when_glyph_was_shifted_without_record_then_before_step_first(font):
    font.slant("j")
    j = font.layer("j")
    j.nodes[0].x += 60  # another tool records only the glyph that it edits
    font.notifyChangesApplied("Other", [j])
    before = font.read()
    assert before["lj"] != font.layer("lj").states[1]
    font.slant("j")
    assert font.titles[-2:] == ["Before Slant", "Slant"]
    font.go(font.step - 1)
    assert font.read() == before


def test_commit_when_user_owns_an_auto_layer_then_left_to_fontlab(font):
    font.layer("lj").autoLayer = True
    font.slant("j")
    assert not font.layer("lj").states


def test_commit_when_glyph_window_hides_the_users_then_they_are_named(font):
    show(font, font.glyphs["j"])
    done = font.slant("j")
    assert done.pending_note.startswith("Undo can leave components misplaced in lj. ")
    assert not font.layer("lj").states
    show(font, font.glyphs["j"], font.glyphs["lj"])
    assert font.slant("j").pending_note == ""
    assert font.layer("lj").states


def test_commit_when_glyph_window_shows_the_name_of_another_font_then_named(font):
    show(font, font.glyphs["j"], build(id=8).glyphs["lj"])
    assert "misplaced in lj." in font.slant("j").pending_note
    assert not font.layer("lj").states


def test_commit_when_user_was_edited_before_then_no_before_step(font):
    font.slant("ij")
    font.slant("eogonek")
    font.slant("iogonek")
    font.slant("o", "eogonek")
    assert set(font.titles) == {"Slant"}


def test_commit_when_user_has_a_record_of_unknown_placement_then_before_step(font):
    """A native edit in between is not in the memory, so its record is written again."""
    lj = font.layer("lj")
    font.notifyChangesApplied("Native", [lj])
    font.slant("j")
    assert font.titles == ["Native", "Before Slant", "Slant"]


def test_commit_when_anchors_or_hints_change_then_no_other_glyph(font):
    show(font, font.glyphs["j"])
    done = font.slant("j", by=0, operation="marks")
    assert done.pending_note == ""
    assert not font.layer("lj").states


def test_commit_when_anchors_of_a_linked_composite_change_then_its_users_share_the_step(font):
    """An attached component follows an anchor, so the left side can move."""
    font.slant("cent", by=0, operation="marks")
    assert font.layer("cents").states


@pytest.mark.parametrize("error", [RuntimeError, ValueError, TypeError])
@pytest.mark.parametrize("name", ["id", "shapes"])
def test_commit_when_a_layer_cannot_be_read_afterwards_then_the_edit_still_succeeds(font, monkeypatch, name, error):
    notify, gone = font.notifyChangesApplied, []
    monkeypatch.setattr(font, "notifyChangesApplied", lambda *args: gone.append(notify(*args)))

    class Removed(Layer):
        def __getattribute__(self, key):
            if key == name and gone:
                raise error("flObject expected")
            return super().__getattribute__(key)

    font.layer("n").__class__ = Removed
    font.slant("n")
    assert font.titles == ["Slant"]


def test_commit_when_the_link_goes_through_an_automatic_composite_then_it_is_followed_not_recorded(font):
    font.layer("i").autoLayer = True
    before = font.read()
    font.slant("idotless", "ij")
    assert font.layer("iogonek").states and not font.layer("i").states
    font.go(0)
    assert font.read() == before


def test_commit_when_hidden_users_did_not_move_then_no_note(font):
    show(font, font.glyphs["j"])
    assert font.slant("j", by=0).pending_note == ""


def test_commit_when_a_pending_link_is_applied_by_an_anchor_edit_then_moved_users_are_named(font):
    """The link was set but not applied; the notification of the anchor edit applies it."""
    font.layer("j").nodes[0].x += 25
    done = font.slant("j", by=0, operation="marks")
    assert done.pending_note == "Undo can leave components misplaced in lj."
    assert font.slant("j", by=0, operation="marks").pending_note == ""


def own_step(font, name, by):
    """A tool that edits ``name`` and sends its own notification."""
    facts = history.auto_facts([("lj", False, ("l", "j")), ("ntilde", False, ("n",))])
    left = history._left_out([font.layer(name)], [font.glyphs[name]], facts)
    font.layer(name).nodes[0].x += by
    font.notifyChangesApplied("Own", [font.layer(name)])
    return left


@pytest.mark.parametrize(("name", "by", "named"), [("j", 60, "lj"), ("j", 0, ""), ("n", 60, "")])
def test_undo_note_when_a_tool_sends_its_own_notification_then_moved_users_are_named(font, name, by, named):
    note = history._undo_note(own_step(font, name, by))
    assert note == (f"Undo can leave components misplaced in {named}." if named else "")


def test_undo_note_when_a_user_cannot_be_read_afterwards_then_it_is_named(font):
    left = own_step(font, "j", 0)
    del font.layer("lj").shapes
    assert history._undo_note(left) == "Undo can leave components misplaced in lj."


def test_commit_when_two_fonts_share_layer_ids_then_memory_is_separate(font):
    font.slant("lj")
    other = build(id=8)
    other.notifyChangesApplied("Native", [other.layer("lj")])  # the same record number
    other.slant("j")
    assert other.titles == ["Native", "Before Slant", "Slant"]


def test_commit_when_a_font_was_closed_then_its_memory_is_dropped(font):
    font.slant("j")
    other = build(id=8)
    other.flWorkspace = NS(instance=lambda: NS(packages=lambda: [other]))
    other.flPackage = lambda item: item
    other.slant("j")
    assert list(_dependents._recorded) == [8]


@pytest.mark.parametrize("name", [".notdef", ".null-alt", "a.sc", "a.sc-old"])
def test_commit_when_link_names_a_dotted_glyph_then_it_is_followed(font, name):
    font.add(name, 40)
    font.add("dot", 40, left=f"={name}")
    font.add("both", 40, [("dot", 90)])
    before = font.read()
    font.slant(name, "both")
    font.go(0)
    assert font.read() == before
