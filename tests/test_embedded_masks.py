# this_file: tests/test_embedded_masks.py
"""Every tool that touches a mask, with the mask stored inside its layer (FontLab 9.2).

The separate form is covered by each tool's own test module. Here the owner
layer must keep its id, name, order, anchors, guides and shapes, always.
"""

from types import SimpleNamespace as NS

import pytest
import test_background_clear_native as clear_tests
import test_background_native as background_tests
import test_studio_layer_manager as manager
from _embedded_masks import View, embed
from _studio_qt import studio_qt  # noqa: F401 - fixture
from test_studio_layer_manager import opened  # noqa: F401 - fixture
from test_teaching_writers_copy_layers import applied, mod, world  # noqa: F401 - fixtures

import fontlabapp.masters.background.mask as masks
from fontlabapp.masters.background.model import Transform
from fontlabapp.masters.background.transaction import BackgroundWriteError


def owner_facts(glyph):
    """Everything of the real layers that a mask operation must not change."""
    return [
        (la.id, la.name, tuple(s.id for s in la.shapes), tuple(la.anchors), tuple(la.guidelines))
        for la in glyph.layers
    ]  # fmt: skip


# ---------------------------------------------------------------- the helper
def simple(*names, inside=("Regular",)):
    pkg = manager.package()
    glyph = pkg.glyphs["A"]
    for name in names:
        glyph.layers.append(
            manager.Layer(glyph, name, manager.outline(1), master=False, mask=name.startswith("mask"))
        )  # fmt: skip
    return embed(glyph, *inside)


def test_helper_when_embedded_then_view_is_told_from_owner(studio_qt):  # noqa: F811
    glyph = simple("mask.Regular")
    body = glyph.findLayer("Regular")
    view = masks.find(body)
    assert view == body and view in glyph.layers  # why == and in are useless here
    assert masks.is_view(view) and not masks.is_view(body)
    assert masks.owner(view) is body and masks.owner(body) is body
    assert masks.embedded(body) is not None and masks.separate(body) is None
    assert [s.id for s in masks.embedded_shapes(body)] == [body.embedded[0].id]
    assert body.anchors and masks.own_anchors(view) == masks.own_guides(view) == ()
    assert masks.find(view) is None


def test_helper_when_separate_then_layer_itself(studio_qt):  # noqa: F811
    glyph = simple("mask.Regular", inside=("none",))
    body, mask = glyph.findLayer("Regular"), glyph.findLayer("mask.Regular")
    assert masks.find(body) is masks.separate(body) is mask
    assert masks.embedded(body) is None and masks.embedded_shapes(body) == []
    assert masks.find(mask) is None  # natively it answers with its foreground
    mask.anchors.append("pin")
    assert masks.own_anchors(mask) == ("pin",)


def test_helper_when_both_forms_then_each_found_and_removed_alone(studio_qt):  # noqa: F811
    glyph = simple("mask.Regular", inside=("none",))
    body, mask = glyph.findLayer("Regular"), glyph.findLayer("mask.Regular")
    body.embedded = manager.outline(1)
    assert masks.is_view(masks.find(body)) and masks.separate(body) is mask
    view = masks.embedded(body)
    masks.remove(glyph, view)
    masks.remove(glyph, view)  # an emptied view must not clear the separate mask
    assert mask in glyph.layers and masks.find(body) is mask
    masks.remove(glyph, mask)
    assert masks.find(body) is None and body in glyph.layers


def test_helper_when_asked_to_remove_a_body_then_refused(studio_qt):  # noqa: F811
    glyph = simple("mask.Regular")
    body = glyph.findLayer("Regular")
    with pytest.raises(ValueError, match="not a background"):
        masks.remove(glyph, body)
    assert body in glyph.layers


# ---------------------------------------------------------------- Clear backgrounds
def clear_setup(monkeypatch, *, both=False):
    backend, _, glyph, body, mask, aux, log, *_ = clear_tests.setup(monkeypatch)
    for layer in glyph.layers:
        layer.anchors, layer.guidelines = [object()], [object()]
    del body.getMaskLayer
    type(body).getMaskLayer = lambda self, create: (
        mask if both and mask in glyph.layers else None
    )
    if not both:
        glyph.layers.remove(mask)
    remove = glyph.removeLayer
    del glyph.removeLayer
    type(glyph).removeLayer = lambda self, layer: remove(layer)
    embed(glyph, "none")
    body.embedded = [NS(id=501, isComponent=False)]
    return backend, glyph, body, mask, aux, log


@pytest.mark.parametrize("masters", [False, True])
def test_clear_when_embedded_then_mask_goes_and_owner_stays(monkeypatch, masters):
    backend, glyph, body, _, _, log = clear_setup(monkeypatch)
    before = owner_facts(glyph)
    result = backend.apply(backend.capture(), masters)
    assert (result["backgrounds"], result["glyphs"], result["layers"]) == (1, 1, 1)
    assert owner_facts(glyph) == before and masks.find(body) is None
    assert log == [("history", 10, 0), ("history", 1, 0), ("notify", (10, 1))]


def test_clear_when_both_forms_then_both_go_and_owner_stays(monkeypatch):
    backend, glyph, body, mask, aux, _ = clear_setup(monkeypatch, both=True)
    assert backend.apply(backend.capture(), False)["backgrounds"] == 2
    assert [la.id for la in glyph.layers] == [body.id, aux.id]
    assert masks.find(body) is None and mask not in glyph.layers


def test_clear_when_only_masters_then_auxiliary_mask_stays(monkeypatch):
    backend, glyph, body, _, aux, _ = clear_setup(monkeypatch)
    aux.embedded = [NS(id=502, isComponent=False)]
    assert backend.apply(backend.capture(), True)["backgrounds"] == 1
    assert not body.embedded and aux.embedded


def test_clear_when_owner_locked_then_refused_before_history(monkeypatch):
    backend, glyph, body, _, _, log = clear_setup(monkeypatch)
    body.isLocked = True
    source = backend.capture()
    with pytest.raises(ValueError, match="is locked"):
        backend.apply(source, False)
    assert body.embedded and log == []


# ---------------------------------------------------------------- Background scale/shift/replace
def background(*, without=()):
    h = background_tests.owned()
    for glyph in h.glyphs:
        embed(glyph)
        body = glyph.findLayer("Regular")
        body.anchors, body.guidelines = [NS(id=71)], [NS(id=72, isHint=True)]
        if glyph.name in without:
            body.embedded = []
    for node in h.glyphs[0].findLayer("Regular").shapes[0].contours[0].nodes():
        node.selected = True
        node.nodeState |= 0x20
    return h


@pytest.mark.parametrize("mode", ["scale", "shift", "replace"])
@pytest.mark.parametrize("flag,reason", [("autoLayer", "automatic"), ("isLocked", "locked")])
def test_embedded_when_owner_protected_then_no_history(mode, flag, reason):
    h = background()
    h.font.glyphs = h.font.glyphs[:1]
    body = h.glyphs[0].findLayer("Regular")
    setattr(body, flag, True)
    assert masks.find(body).autoLayer is False
    with pytest.raises(ValueError, match=rf"a \(Regular\).*{reason}"):
        h.backend.capture(mode)
    assert not h.events


@pytest.mark.parametrize("flag,reason", [("autoLayer", "automatic"), ("isLocked", "locked")])
def test_replace_when_new_mask_owner_becomes_protected_then_no_write(flag, reason):
    h = background(without=("b",))
    source = h.backend.capture("replace")
    body = h.glyphs[1].findLayer("Regular")
    setattr(body, flag, True)
    with pytest.raises(ValueError, match="changed"):
        h.backend.apply(source, None)
    assert not h.events and not body.embedded


@pytest.mark.parametrize("mode", ["scale", "shift"])
def test_transform_when_embedded_then_only_mask_nodes_move(mode):
    h = background()
    body = h.glyphs[0].findLayer("Regular")
    before = owner_facts(h.glyphs[0])
    assert h.backend.apply(h.backend.capture(mode), Transform(mode, 50))["changed"] == 1
    assert owner_facts(h.glyphs[0]) == before
    x = body.embedded[0].contours[0].nodes()[0].position.x()
    assert x == {"scale": 5, "shift": 60}[mode]
    notified = [e[1][1] for e in h.events if e[0] == "notify"][0]
    assert body in notified and not any(isinstance(x, View) for x in notified)


def test_replace_when_embedded_then_owner_anchors_and_guides_survive():
    h = background(without=("b",))
    before = [owner_facts(g) for g in h.glyphs]
    assert h.backend.apply(h.backend.capture("replace"), None)["changed"] == 2
    assert [owner_facts(g) for g in h.glyphs] == before
    for glyph in h.glyphs:
        (shape,) = glyph.findLayer("Regular").embedded
        assert shape.contours[0].nodes()[0].position.x() == 0


@pytest.mark.parametrize("without", [(), ("b",)])
@pytest.mark.parametrize("fail", [1, 2])
def test_replace_when_insert_fails_then_exact_earlier_state(without, fail):
    h = background(without=without)
    bodies = [g.findLayer("Regular") for g in h.glyphs]
    before = [(owner_facts(b.glyph), [s.id for s in b.embedded]) for b in bodies]
    bodies[0 if fail == 1 else 1].fail_mask_insert = 1
    with pytest.raises(BackgroundWriteError) as caught:
        h.backend.apply(h.backend.capture("replace"), None)
    assert len(caught.value.errors) == 1
    after = [(owner_facts(b.glyph), [s.id for s in b.embedded]) for b in bodies]
    assert after == before
    assert (masks.find(bodies[1]) is None) is bool(without)


def test_replace_when_new_mask_write_fails_late_then_mask_removed_again():
    h = background(without=("a", "b"))
    bodies = [g.findLayer("Regular") for g in h.glyphs]
    bodies[1].fail_mask_insert = 1  # glyph a already has its new mask then
    with pytest.raises(BackgroundWriteError):
        h.backend.apply(h.backend.capture("replace"), None)
    assert [b.embedded for b in bodies] == [[], []]
    assert all(b in b.glyph.layers for b in bodies)


def test_replace_when_nothing_selected_then_masks_empty_and_repeat_is_noop():
    h = background()
    for node in h.glyphs[0].findLayer("Regular").shapes[0].contours[0].nodes():
        node.selected = False
    assert h.backend.apply(h.backend.capture("replace"), None)["changed"] == 2
    assert all(masks.find(g.findLayer("Regular")) is None for g in h.glyphs)
    assert h.backend.apply(h.backend.capture("replace"), None)["changed"] == 0


# ---------------------------------------------------------------- Layer Manager
@pytest.fixture
def kept(monkeypatch):
    import fontlabapp.core.history.glyphs as history

    monkeypatch.setattr(history, "component_history", lambda shape: [shape.id])


def backup_package():
    """A: Regular and its backup, both with a mask inside."""
    pkg = manager.package()
    glyph = pkg.glyphs["A"]
    glyph.layers += [
        manager.Layer(glyph, "Regular backup v1", manager.outline(3), master=False),
        manager.Layer(glyph, "sketch", master=False),
    ]
    embed(glyph)
    glyph.findLayer("Regular").embedded = manager.outline(2)
    glyph.findLayer("Regular backup v1").embedded = [manager.Shape(0, "B")]
    return pkg, glyph


def test_cleanup_when_embedded_then_masks_listed_and_cleared_inside(opened, kept):  # noqa: F811
    pkg, glyph = backup_package()
    app = opened(pkg, selection=["A"])
    panel = manager.cleanup(app, "Delete ticked")
    assert [(r[1], r[2][1], r[2][2]) for r in manager.rows(panel)] == [
        ("mask.Regular", "mask", 2),
        ("mask.Regular backup v1", "mask", 0),
        ("Regular backup v1", "backup", 3),
        ("sketch", "other", 0),
    ]
    before = manager_facts(glyph)
    body, backup = (glyph.findLayer(n) for n in ("Regular", "Regular backup v1"))
    retained = [s.id for s in body.embedded + backup.embedded]
    panel.kind_buttons["mask"].click()
    assert [r[2][3] for r in manager.rows(panel)] == ["yes", "yes", "", ""]
    panel.press()
    (call,) = app.history.calls
    assert call.layers == [("A", "Regular"), ("A", "Regular backup v1")]
    assert call.retain == retained
    assert manager_facts(glyph) == before and not body.embedded and not backup.embedded
    assert manager.text(panel.status) == "Deleted 2 layers from 1 glyph"


def manager_facts(glyph):
    return [
        (la.id, la.name, [s.id for s in la.shapes], list(la.anchors))
        for la in glyph.layers
    ]


def test_cleanup_when_backup_ticked_then_its_mask_goes_with_it(opened, kept):  # noqa: F811
    pkg, glyph = backup_package()
    app = opened(pkg, selection=["A"])
    panel = manager.cleanup(app, "Delete ticked")
    backup = glyph.findLayer("Regular backup v1")
    for name in ("Regular backup v1", "mask.Regular backup v1"):
        panel.grid.select("A", name)
        panel.row_button.click()
    panel.press()
    (call,) = app.history.calls
    assert call.layers == [("A", "Regular")]
    assert call.retain == [s.id for s in backup.shapes + backup.embedded]
    assert backup not in glyph.layers and glyph.findLayer("Regular").embedded


def test_cleanup_when_owner_shown_or_locked_then_only_lock_keeps_mask(opened, kept):  # noqa: F811
    pkg, glyph = backup_package()
    glyph.active = glyph.findLayer("Regular")
    glyph.findLayer("Regular backup v1").isLocked = True
    app = opened(pkg, selection=["A"])
    panel = manager.cleanup(app, "Delete ticked")
    assert [r[2][2] for r in manager.rows(panel)][:2] == [2, "locked layer (kept)"]


def test_restore_when_backup_has_embedded_mask_then_one_layer_deleted(opened, kept):  # noqa: F811
    pkg, glyph = backup_package()
    app = opened(pkg, selection=["A"])
    panel = manager.backups(app, "Restore")
    backup, body = (glyph.findLayer(n) for n in ("Regular backup v1", "Regular"))
    own = [s.id for s in body.embedded]
    panel.delete_after.setChecked(True)
    panel.press()
    (call,) = app.history.calls
    assert call.retain == [s.id for s in backup.shapes + backup.embedded]
    assert backup not in glyph.layers and body in glyph.layers
    assert [s.id for s in body.embedded] == own and len(body.shapes) == 3
    assert "deleted 1 layer" in manager.text(panel.status)


def test_use_as_master_when_embedded_then_no_mask_rename_and_masks_travel(opened):  # noqa: F811
    pkg, glyph = backup_package()
    old, new = (glyph.findLayer(n) for n in ("Regular", "Regular backup v1"))
    new.name = "Regular@ old"
    inside = [s.id for s in new.embedded]
    app = opened(pkg, selection=["A"])
    panel = manager.backups(app, "Use as master")
    assert [r[2][0] for r in manager.rows(panel)] == ["master", "chosen"]
    panel.apply()
    assert new.name == "Regular" and old.name.startswith("Regular backup ")
    assert [s.id for s in new.embedded] == inside


def test_empty_when_layer_has_embedded_mask_then_kept(opened):  # noqa: F811
    pkg, glyph = backup_package()
    glyph.layers.append(manager.Layer(glyph, "blank", master=False))
    embed(glyph, "none")  # upgrades the new layer; clears the lists below
    glyph.findLayer("sketch").embedded = manager.outline(1)
    app = opened(pkg, selection=["A"])
    panel = manager.cleanup(app, "Empty layers")
    assert [r[1] for r in manager.rows(panel)] == ["blank"]
    panel.press()
    assert glyph.findLayer("blank") is None and glyph.findLayer("sketch").embedded


def test_duplicate_when_embedded_then_mask_shapes_repaired_too(opened):  # noqa: F811
    pkg, glyph = backup_package()
    app = opened(pkg, selection=["A"])
    panel = manager.backups(app, "Back up")
    panel.press()
    (call,) = app.history.calls
    body = glyph.findLayer("Regular")
    made = glyph.layers[-1]
    assert made.embedded and not masks.is_view(made)
    assert [old for old, _ in app.restored] == [
        s.id for s in body.shapes + body.embedded
    ]


# ---------------------------------------------------------------- Copy Layers From Font (both copies)
@pytest.fixture(params=["teaching", "studio"])
def copier(request, applied, mod, monkeypatch):  # noqa: F811
    """(survey rows, apply) of both ports on the teaching writer's fakes."""
    from test_teaching_writers_copy_layers import Shape

    monkeypatch.setattr(Shape, "id", property(id), raising=False)
    for number, layer in enumerate(applied.dst._glyphs["A"].layers):
        layer.id, layer.isMaskLayer = number, False
        layer.changed, layer.update = lambda: None, lambda: True
    embed(applied.dst._glyphs["A"])
    seen = applied.seen
    if request.param == "teaching":
        module, write = mod, lambda plan: mod.apply_plan(plan, True)
    else:
        import fontlabapp.anchors.writer as anchors
        import fontlabapp.contours.copy as copies
        import fontlabapp.masters.layers.writer as writer
        import fontlabapp.studios.layer_manager._from_font as module

        for name, value in dict(anchors=anchors, copies=copies, writer=writer,
                                fl=NS(flLayer=lambda: None)).items():  # fmt: skip
            monkeypatch.setattr(module, name, value)
        monkeypatch.setattr(module, "resolve", lambda s, d: (applied.src, applied.dst))

        def commit(tool, title, existing, owners, mutate, **kw):
            seen.made = mutate()
            seen.existing, seen.missed = existing, kw["read_back"]()
            return NS(mismatches=seen.missed, pending_note="", pending_updates=())

        monkeypatch.setattr(module, "commit", commit)
        write = lambda plan: module.apply_plan(None, plan, True)  # noqa: E731
    plan = lambda: module.make_plan(1, 2, ["A"], [("Light", "Regular")], "Mask", ".c")  # noqa: E731
    return NS(plan=plan, write=write, world=applied, seen=seen)


@pytest.mark.parametrize("existing", [False, True])
def test_from_font_when_mask_embedded_then_outlines_only(copier, existing):
    from test_teaching_writers_copy_layers import Shape

    glyph = copier.world.dst._glyphs["A"]
    body = glyph.layers[0]
    old = Shape()
    body.embedded = [old] if existing else []
    before = [(la.id, la.name, la.shapes[:], la.anchors[:], la.advanceWidth) for la in glyph.layers]  # fmt: skip
    plan = copier.plan()
    assert plan["rows"][0]["note"] == ""
    assert (plan["rows"][0]["before"] is not None) is existing
    assert copier.write(plan)["changed"] == 1 and copier.seen.missed == []
    after = [(la.id, la.name, la.shapes[:], la.anchors[:], la.advanceWidth) for la in glyph.layers]  # fmt: skip
    assert after == before  # the source's anchor "top" 5,6 must not reach the body
    assert len(body.embedded) == 1 and body.embedded[0] is not old
    if hasattr(copier.seen, "existing"):
        assert copier.seen.existing[0] is body and copier.seen.made == []


def test_from_font_when_embedded_mask_has_component_then_kept(copier):
    from test_teaching_writers_copy_layers import Shape

    shape = Shape(component=True)
    copier.world.dst._glyphs["A"].layers[0].embedded = [shape]
    assert "components" in copier.plan()["rows"][0]["note"]
