# this_file: tests/test_wp05_outline_editing.py
"""Named Outline Doctor/Curve Editor tabs retain guards and accepted plans."""

import importlib
import sys
from types import SimpleNamespace as NS

import pytest
from PySide6.QtWidgets import QComboBox, QLabel, QPushButton
from _outline_fakes import OShape, T, blob
from _studio_qt import assert_tabs_fit, replace_text, studio_qt  # noqa: F401
from test_studio_outline_doctor import font, same_small
from test_studio_outline_doctor import qt_doctor as _qt_doctor

qt_doctor = _qt_doctor


@pytest.fixture
def editor(qt_doctor, monkeypatch):
    monkeypatch.delitem(sys.modules, "fontlabapp.fontui.outline_editing", raising=False)
    module = importlib.import_module("fontlabapp.fontui.outline_editing")
    pkg = font(A=same_small)
    for master in pkg.masters:
        object.__setattr__(pkg.layer("A", master), "advanceWidth", 600)
        for shape in pkg.layer("A", master).shapes:
            shape.transform = T()
    preview = qt_doctor.modules.lifecycle.Owned(None)
    preview.load = lambda *a: None
    preview.set_overlay = lambda *a: None
    preview.highlight = lambda **kw: None
    preview.refresh = lambda: None
    shell = module.show(
        "Outline Doctor",
        package=lambda: pkg,
        font=lambda: object(),
        preview=lambda *a: preview,
    )
    qt_doctor.owned.append(shell)
    return NS(module=module, shell=shell, pkg=pkg)


def attached_rounding(editor, monkeypatch, mixed=False):
    from fontlabapp.components import creation

    target = editor.pkg.layer("A", "Regular")
    attached = OShape(component="acute", transform=T(10.6))
    attached.id = 1
    attached.contentLocked = True
    target.shapes[:] = [attached]
    if mixed:
        free = OShape(component="acute", transform=T(11.6))
        free.id = 2
        target.shapes.append(free)
    elements = [
        {"component": {"glyphName": "acute", "attached": shape.id == 1}}
        for shape in target.shapes
    ]
    data = {"layers": [{"name": "Regular", "elements": elements}]}
    monkeypatch.setattr(creation, "_glyph_data", lambda pkg, glyph: data)
    tab = next(
        t for t in editor.shell.operation_tabs if t.check().key == "round_coordinates"
    )
    replace_text(tab.glyphs_field, "A")
    return tab, target, elements


def test_round_when_only_attached_then_no_preview_approval(editor, monkeypatch):
    tab, _, _ = attached_rounding(editor, monkeypatch)
    choices = editor.shell.tabs.currentWidget().findChildren(QComboBox)
    next(box for box in choices if box.objectName() == "operation").setCurrentIndex(2)
    editor.shell.preview_button.click()
    assert not tab.ready() and not editor.shell.apply_button.isEnabled()
    assert (
        editor.shell.status.text()
        == "Nothing to change. All components are attached by anchors. Move the anchors instead."
    )
    assert tab.records[0][2][-1] == "Attached by anchors: move the anchor instead."
    assert (
        "attached by anchors" in tab.inputs["round_coordinates"]["offsets"].statusTip()
    )


def test_round_when_mixed_then_only_free_offsets_are_rounded(editor, monkeypatch):
    tab, target, _ = attached_rounding(editor, monkeypatch, mixed=True)
    attached, free = target.shapes

    def snap_back():
        attached.transform = T(10.6)

    def history(label, glyphs, mutate, **kw):
        mutate()
        target.update()
        return NS(mismatches=kw["read_back"]())

    target.update = snap_back
    monkeypatch.setattr(editor.shell, "history", history)
    tab.preview_changes()
    assert tab.ready() and tab.apply_changes()
    assert attached.log == [] and free.transform.dx() == 12


def test_round_when_detached_since_preview_then_no_hidden_move(editor, monkeypatch):
    tab, target, elements = attached_rounding(editor, monkeypatch, mixed=True)
    tab.preview_changes()
    elements[0]["component"]["attached"] = False
    monkeypatch.setattr(
        editor.shell, "history", lambda *a, **k: pytest.fail("stale write")
    )
    assert not tab.apply_changes()
    assert target.shapes[0].log == []


@pytest.mark.parametrize("change", ["base", "id", "source", "hints"])
def test_round_refuses_retargeted_or_newly_eligible_offset(editor, monkeypatch, change):
    tab, target, elements = attached_rounding(editor, monkeypatch, mixed=True)
    free = target.shapes[1]
    free.shapeData.componentLayer = "Regular"
    if change == "hints":
        target.hasHints = True
    tab.preview_changes()
    if change == "base":
        free.shapeData.componentGlyph = "grave"
        elements[1]["component"]["glyphName"] = "grave"
    elif change == "id":
        free.id = 3
    elif change == "source":
        free.shapeData.componentLayer = "Bold"
    else:
        target.hasHints = False
    monkeypatch.setattr(
        editor.shell, "history", lambda *a, **k: pytest.fail("stale write")
    )
    assert not tab.ready()
    if change == "hints":
        with pytest.raises(ValueError, match="Preview"):
            tab.apply_changes()
    else:
        assert not tab.apply_changes()
    assert free.transform.dx() == 11.6


def test_round_when_locked_attachment_is_on_grid_then_round_free_offset(
    editor, monkeypatch
):
    tab, target, _ = attached_rounding(editor, monkeypatch, mixed=True)
    attached, free = target.shapes
    attached.transform = T(10)

    def history(label, glyphs, mutate, **kw):
        mutate()
        return NS(mismatches=kw["read_back"]())

    monkeypatch.setattr(editor.shell, "history", history)
    tab.preview_changes()
    assert tab.ready() and tab.apply_changes()
    assert not attached.log and free.transform.dx() == 12


def test_round_when_layer_with_free_component_is_locked_then_refuse(editor, monkeypatch):
    tab, target, _ = attached_rounding(editor, monkeypatch, mixed=True)
    target.isLocked = True
    tab.preview_changes()
    assert "A" in tab.studio.status and "locked" in tab.studio.status
    assert not tab.ready()


@pytest.mark.parametrize("native", [False, True])
def test_round_only_checks_locks_on_changed_outlines(editor, native):
    tab = editor.shell.operation_tabs[-1]
    check = editor.module.by_key("round_coordinates") if native else tab.check()
    target = editor.pkg.layer("A", "Regular")
    locked = target.shapes[0]
    locked.contentLocked = True
    free = same_small(editor.pkg.log, "Regular")[0]
    free.transform = T()
    target.shapes.append(free)
    free.contours[0].nodes()[0].x = 0.6
    assert tab.studio.plan(check, names=["A"])[0].edits
    locked.contours[0].nodes()[0].x = 0.6
    row = tab.studio.plan(check, names=["A"])[0]
    assert not row.edits and "locked" in row.note
    assert not tab.studio.fix(check, names=["A"])
    assert free.contours[0].nodes()[0].x == 0.6


def test_round_when_standalone_then_omit_attached_edits(editor, monkeypatch):
    _, target, _ = attached_rounding(editor, monkeypatch, mixed=True)
    route = importlib.import_module(
        "fontlabapp.fontui.outline_routes.round_coordinates"
    )
    enabled = NS(isChecked=lambda: True)
    panel = NS(package=editor.pkg, grid=NS(value=1), offsets=enabled, anchors=enabled)
    plan = route.RoundCoordinates.planner(panel)
    attached, free = plan(editor.pkg.findName("A"), "Regular", target)
    assert attached.edit is None and attached.key == 1
    assert attached.new == "Attached by anchors: move the anchor instead."
    assert free.edit[1] == target.shapes[1]


def with_extremes(editor):
    for master in editor.pkg.masters:
        editor.pkg.layer("A", master).shapes[0].contours.append(blob(editor.pkg.log))


def test_named_routes_and_preview_apply_guard(editor):
    with_extremes(editor)
    assert len(editor.shell.operation_tabs) == 9
    tab = editor.shell.operation_tabs[0]
    replace_text(tab.glyphs_field, "A")
    with pytest.raises(ValueError, match="Preview"):
        tab.apply_changes()
    tab.preview_changes()
    assert tab.ready()
    editor.pkg.layer("A", "Regular").shapes[0].contours[0].nodes()[0].x += 1
    assert not tab.ready()
    with pytest.raises(ValueError, match="changed"):
        tab.apply_changes()


def test_preview_keeps_staged_plan_until_discard(editor):
    with_extremes(editor)
    tab = editor.shell.operation_tabs[0]
    replace_text(tab.glyphs_field, "A")
    tab.preview_changes()
    editor.shell._run_action("refresh")
    assert "Apply or revert" in editor.shell.status.text()
    tab.discard()
    assert not tab.ready()
    assert editor.pkg.writes() == []


def test_curve_editor_has_five_exact_routes_and_rejects_unknown(editor, qt_doctor):
    with pytest.raises(ValueError):
        editor.module.show("Unknown")
    shell = editor.module.show(
        "Curve Editor",
        package=lambda: editor.pkg,
        font=lambda: object(),
        preview=lambda *a: None,
    )
    qt_doctor.owned.append(shell)
    assert [tab.check().title for tab in shell.operation_tabs] == [
        "Curve All Straights",
        "Straighten All Curves",
        "Straighten Short Curves",
        "Retract Handles",
        "Simplify Selected Nodes",
    ]
    for tab in shell.operation_tabs[:2]:
        help_text = tab.table.view.statusTip()
        assert "first selected occurrence" in help_text
        assert "without a selected layer" in help_text
        assert "closed PostScript contours" in help_text
    shell.tabs.setCurrentIndex(2)
    qt_doctor.app.processEvents()
    short = shell.operation_tabs[2]
    fields = short.inputs["straighten_short_curves"]
    labels = {label.text(): label for label in short.widget.findChildren(QLabel)}
    handles = labels["Handles within"].geometry()
    assert handles.left() - fields["chord"].geometry().right() > (
        fields["handles"].geometry().left() - handles.right()
    )


def test_apply_original_fix_and_reject_locked_shape(editor, monkeypatch):
    tab = editor.shell.operation_tabs[4]  # Delete Small Contours
    replace_text(tab.glyphs_field, "A")
    calls = []

    def history(label, glyphs, mutate, **kw):
        calls.append(label)
        mutate()
        return NS(mismatches=kw["read_back"]())

    monkeypatch.setattr(editor.shell, "history", history)
    tab.preview_changes()
    assert tab.apply_changes() is True
    assert calls and not tab.ready()
    target = editor.pkg.layer("A", "Regular")
    target.shapes[0].contentLocked = True
    tab.preview_changes()
    assert "A" in tab.studio.status and "locked" in tab.studio.status
    assert not tab.ready()


def test_legacy_adapter_keeps_edits_and_reports_advice(editor):
    from fontlabapp.contours.writer import Change

    calls = []
    legacy = NS(
        prepare=lambda layer, edits: calls.append(("prepare", edits)) or edits,
        write=lambda layer, edits: calls.append(("write", edits)),
        check=lambda rows: ["mismatch"],
        advice=["save risk"],
    )
    check = editor.module.native_check(
        "x",
        "Example",
        lambda layer, values, context: [Change("n", "old", "new", 42)],
        legacy,
    )
    rows = check.plan("layer", {}, None)
    assert rows[0].edit == 42
    check.write("layer", [42], {})
    assert calls == [("prepare", [42]), ("write", [42])]
    assert check.verify("layer", [42]) == ["mismatch"]
    assert check.advise("layer", [42]) == ["save risk"]


def test_during_preview_mutation_invalidates_acceptance(editor, monkeypatch):
    tab = editor.shell.operation_tabs[0]
    replace_text(tab.glyphs_field, "A")
    target = editor.pkg.layer("A", "Regular")
    monkeypatch.setattr(
        tab, "preview_fix", lambda: setattr(target, "advanceWidth", 601)
    )
    with pytest.raises(ValueError, match="during preview"):
        tab.preview_changes()
    assert not tab.ready()


def test_missing_target_is_recorded_and_default_preview_read_only(editor, monkeypatch):
    tab = editor.shell.operation_tabs[0]
    replace_text(tab.glyphs_field, "A")
    monkeypatch.setattr(tab.studio, "layer", lambda *args: None)
    assert ("A", "Regular", None) in tab.signature()[-1]
    calls = []
    monkeypatch.setattr(
        editor.module.fontui, "glyph_view", lambda *a, **kw: calls.append(kw)
    )
    editor.module._preview(editor.shell, editor.shell.outline_doctor)
    assert calls[0]["read_only"] is True and calls[0]["controls"] is False
    empty = editor.module.show(package=lambda: None, font=lambda: None)
    assert "Open a font" in empty.status.text()
    empty.close()


def test_hidden_hint_action_and_changed_font_refuse(editor, monkeypatch):
    tab = editor.shell.operation_tabs[0]
    assert tab.remove_hints() == 0
    for button in tab.widget.findChildren(QPushButton):
        if button.text() == "Remove PostScript hints":
            assert button.isHidden() and not button.isEnabled()
    monkeypatch.setattr(tab.studio, "_selection", lambda: ["A"])
    assert tab.use_selection() == ["A"]
    monkeypatch.setattr(
        editor.shell,
        "_package",
        lambda: (_ for _ in ()).throw(ValueError("active font changed")),
    )
    assert tab.use_selection() == []
    tab.row_chosen("A", "Regular")
    assert "Preview unavailable" in editor.shell.status.text()


def test_source_raw_flags_and_notes_are_part_of_acceptance(editor):
    with_extremes(editor)
    tab = editor.shell.operation_tabs[0]
    replace_text(tab.glyphs_field, "A")
    tab.preview_changes()
    shape = editor.pkg.layer("A", "Regular").shapes[0]
    shape.note = "changed after preview"
    assert not tab.ready()
    tab.preview_changes()
    shape.contours[0].nodes()[0].nodeState = 0x8000
    assert not tab.ready()


def test_prepared_payload_replaces_input_and_wrong_count_refuses(editor):
    from fontlabapp.contours.writer import Change

    strategy = NS(
        prepare=lambda layer, edits: [(42, "prepared")],
        write=lambda *args: None,
        check=lambda rows: [],
    )
    operation = editor.module.native_check(
        "x", "X", lambda *a: [Change("n", "", "", 42)], strategy
    )
    assert operation.plan(None, {}, None)[0].edit == (42, "prepared")
    strategy.prepare = lambda layer, edits: []
    with pytest.raises(ValueError, match="no longer match"):
        operation.plan(None, {}, None)


@pytest.mark.parametrize(
    "key,function",
    [
        ("add_extremes", "extreme_changes"),
        ("delete_close_points", "changes"),
        ("delete_duplicate_contours", "duplicate_changes"),
        ("delete_small_contours", "small_changes"),
        ("fix_zero_handles", "zero_changes"),
        ("remove_overlap", "overlap_changes"),
        ("round_coordinates", "round_changes"),
        ("straighten_short_curves", "straighten_changes"),
        ("retract_handles", "changes"),
        ("curve_all_straights", "changes"),
        ("straighten_all_curves", "changes"),
    ],
)
def test_named_tabs_call_same_migrated_original_strategy(
    editor, monkeypatch, key, function
):
    route = importlib.import_module("fontlabapp.fontui.outline_routes." + key)
    calls = []
    monkeypatch.setattr(route, function, lambda *args: calls.append(args) or [])
    monkeypatch.setattr(
        editor.module.layer_selection,
        "capture",
        lambda deadline, *, editing: NS(
            occurrences=(NS(glyph_name="A", layer="reference"),)
        ),
    )
    title = "Outline Doctor" if key in editor.module.OUTLINE else "Curve Editor"
    operation = next(c for c in editor.module.checks(title) if c.key == key)
    assert (
        operation.plan(
            "layer", operation.defaults(), NS(glyph="A", reference="reference")
        )
        == []
    )
    assert calls[0][0] == "layer"


def test_conversion_missing_selection_is_note_and_source_context_is_reviewed(
    editor, monkeypatch, qt_doctor
):
    capture = NS(occurrences=())
    monkeypatch.setattr(
        editor.module.layer_selection, "capture", lambda deadline, *, editing: capture
    )
    route = importlib.import_module(
        "fontlabapp.fontui.outline_routes.curve_all_straights"
    )
    assert editor.module._conversion(route, None, NS(glyph="A"))[0].edit is None
    shell = editor.module.show(
        "Curve Editor",
        package=lambda: editor.pkg,
        font=lambda: object(),
        preview=lambda *a: None,
    )
    qt_doctor.owned.append(shell)
    tab = shell.operation_tabs[0]
    replace_text(tab.glyphs_field, "A")
    tab.preview_changes()
    tab.discard()
    assert tab.signature()[-2][0] is capture


def test_straighten_route_rejects_quadratic_and_malformed_spans(editor):
    from _outline_fakes import OContour

    route = importlib.import_module(
        "fontlabapp.fontui.outline_routes.straighten_all_curves"
    )
    with pytest.raises(ValueError, match="closed PostScript"):
        route.spans(OContour([(0, 0, True)], tt=True))
    with pytest.raises(ValueError, match="unsupported segment"):
        route.spans(OContour([(0, 0, True), (1, 1, False), (2, 0, True)]))
    with pytest.raises(RuntimeError, match="refused segment conversion"):
        route.ConversionEditor().write(
            None, [(None, [NS(convertToLine=lambda: False)], 0)]
        )


def test_straighten_route_keeps_mismatched_types_and_missing_selected_glyph(
    editor, monkeypatch
):
    from _outline_fakes import OContour, OShape

    route = importlib.import_module(
        "fontlabapp.fontui.outline_routes.straighten_all_curves"
    )
    reference = NS(
        shapes=[
            OShape(
                [OContour([(0, 0, True), (1, 1, True), (2, 0, True)])], transform=T()
            )
        ]
    )
    target = NS(
        shapes=[
            OShape(
                [OContour([(0, 0, True), (1, 1, False), (2, 0, True)])], transform=T()
            )
        ]
    )
    assert "incompatible point types" in route.changes(target, reference)[0].new
    monkeypatch.setattr(
        route.layer_selection,
        "capture",
        lambda deadline, *, editing: NS(occurrences=()),
    )
    planner = route.ToolPanel.planner(NS())
    assert (
        "no current selected layer" in planner(NS(name="A"), "Regular", target)[0].new
    )


@pytest.mark.parametrize("title", ["Outline Doctor", "Curve Editor"])
def test_open_has_selection_and_help_for_every_operation(
    editor, qt_doctor, monkeypatch, title
):
    from fontlabapp.qt.help import missing_help
    import fontlabapp.core.scripting as scripting

    monkeypatch.setattr(scripting, "names_selected_names", lambda: ["A"])
    shell = editor.module.show(
        title,
        package=lambda: editor.pkg,
        font=lambda: object(),
        preview=lambda *a: None,
    )
    qt_doctor.owned.append(shell)
    assert_tabs_fit(shell)
    assert shell.tabs.count() <= 6
    assert "credits and licences" in shell.about.text()
    visible = set()
    for index in range(shell.tabs.count()):
        shell.tabs.setCurrentIndex(index)
        choices = shell.tabs.currentWidget().findChild(QComboBox, "operation")
        for choice in range(choices.count() if choices else 1):
            if choices:
                choices.setCurrentIndex(choice)
            assert missing_help(shell.widget) == []
            visible.update(
                t.check().key for t in shell.operation_tabs if t.widget.isVisible()
            )
    assert visible == {t.check().key for t in shell.operation_tabs}
    assert all(t.names() == ["A"] and t.accepted is None for t in shell.operation_tabs)
    assert editor.pkg.writes() == []


def test_grouped_actions_preserve_each_preview_and_dispatch_to_visible_task(editor):
    with_extremes(editor)
    shell = editor.shell
    first = shell.operation_tabs[0]
    replace_text(first.glyphs_field, "A")
    shell.preview_button.click()
    assert first.ready()
    chooser = shell.tabs.currentWidget().findChild(QComboBox, "operation")
    chooser.setCurrentIndex(1)
    assert not shell.apply_button.isEnabled()
    assert first.ready()
    chooser.setCurrentIndex(0)
    assert shell.apply_button.isEnabled()
    assert editor.pkg.writes() == []


def test_round_preview_when_linked_then_note_only_horizontal_extent_change(editor):
    tab = editor.shell.operation_tabs[-1]
    replace_text(tab.glyphs_field, "A")
    layer = editor.pkg.layer("A", "Regular")
    layer.metricsLeft = "=H"
    node = layer.shapes[0].contours[0].nodes()[0]
    node.y = 0.25
    tab.preview_changes()
    assert "Linked sidebearings" not in editor.shell.status.text()
    node.x = -0.25
    tab.preview_changes()
    assert "Linked sidebearings stay as they are: A." in editor.shell.status.text()


@pytest.mark.parametrize(
    "title, pages", [("Outline Doctor", (0, 2, 3)), ("Curve Editor", (2, 4))]
)
def test_no_changes_disable_apply_on_each_page(editor, qt_doctor, title, pages):
    shell = editor.module.show(
        title, package=lambda: editor.pkg, font=object, preview=lambda *a: None
    )
    qt_doctor.owned.append(shell)
    for tab in shell.operation_tabs:
        replace_text(tab.glyphs_field, "A")
    for page in pages:
        shell.tabs.setCurrentIndex(page)
        shell.preview_button.click()
        assert shell.status.text().startswith("Nothing to change."), shell.status.text()
        assert not shell.apply_button.isEnabled()
    assert editor.pkg.writes() == []


@pytest.mark.parametrize("lock", ["shape", "layer", "auto"])
@pytest.mark.parametrize("compatible", [True, False])
def test_locked_or_automatic_master_skips_layer_or_whole_glyph(
    editor, monkeypatch, lock, compatible
):
    pkg = editor.pkg
    pkg.add("B", same_small)
    for master in pkg.masters:
        pkg.layer("B", master).shapes[0].transform = T()
    layer = pkg.layer("A", "Bold")
    if lock == "shape":
        layer.shapes[0].contentLocked = True
    else:
        object.__setattr__(layer, "autoLayer" if lock == "auto" else "isLocked", True)
    tab = editor.shell.operation_tabs[4]
    replace_text(tab.glyphs_field, "A B")
    tab.compatible.setChecked(compatible)
    written = []

    def history(label, glyphs, mutate, **kw):
        written.extend((l.glyph, l.master) for l in kw["layers"])
        mutate()
        return NS(mismatches=kw["read_back"]())

    monkeypatch.setattr(editor.shell, "history", history)
    tab.preview_changes()
    assert tab.ready() and "A" in tab.studio.status and "Bold" in tab.studio.status
    assert tab.apply_changes()
    assert "A" in tab.studio.status and "Bold" in tab.studio.status
    expected = [] if compatible or lock == "auto" else [("A", "Regular")]
    assert written == expected + [("B", "Regular"), ("B", "Bold")]
    assert len(layer.shapes[0].contours) == 2


def test_all_locked_names_every_glyph_and_refuses_apply(editor):
    editor.pkg.add("B", same_small)
    for glyph in ("A", "B"):
        for master in editor.pkg.masters:
            editor.pkg.layer(glyph, master).shapes[0].contentLocked = True
    tab = editor.shell.operation_tabs[0]
    replace_text(tab.glyphs_field, "A B")
    editor.shell.preview_button.click()
    status = editor.shell.status.text()
    assert (
        "Nothing to change." in status
        and "A" in status
        and "B" in status
        and "locked" in status
    )
    assert not editor.shell.apply_button.isEnabled()
    assert not editor.pkg.writes()


def test_lock_changed_since_preview_invalidates_approval(editor):
    tab = editor.shell.operation_tabs[4]
    replace_text(tab.glyphs_field, "A")
    tab.preview_changes()
    assert tab.ready()
    editor.pkg.layer("A", "Bold").shapes[0].contentLocked = True
    assert not tab.ready()
    with pytest.raises(ValueError, match="Preview"):
        tab.apply_changes()
    assert not editor.pkg.writes()


@pytest.mark.parametrize(("handle_x", "expected"), [(50, []), (40, ["Regular"])])
def test_curve_check_when_a_handle_sits_on_its_node_then_a_sharp_node_is_accepted(
    handle_x, expected
):
    """FontLab cannot make a node smooth when its rounded handle has no length."""
    from fontlabapp.fontui.outline_routes import curve_all_straights as route

    def node(x, on, smooth=False):
        return NS(x=x, y=0, smooth=smooth, isOn=lambda: on)

    nodes = [node(0, True, True), node(handle_x, False), node(50, True), node(60, False)]
    contour = NS(nodes=lambda: nodes, nodesCount=4)
    prepared = [(NS(name="Regular"), [(contour, [], 4)])]

    assert route.ConversionEditor().check(prepared) == expected


@pytest.fixture
def curve_shell(editor, qt_doctor):
    shell = editor.module.show(
        "Curve Editor", package=lambda: editor.pkg, font=object, preview=lambda *a: None
    )
    qt_doctor.owned.append(shell)
    for tab in shell.operation_tabs[:2]:
        replace_text(tab.glyphs_field, "A")
    return shell


@pytest.mark.parametrize("operation", [0, 1])
def test_conversion_refuses_embedded_background_before_planning(
    editor, curve_shell, monkeypatch, operation
):
    tab = curve_shell.operation_tabs[operation]
    layer = editor.pkg.layer("A", "Regular")
    row = NS(glyph_name="A", layer=layer, geometry_view=True)
    monkeypatch.setattr(
        editor.module.layer_selection, "capture", lambda *a, **k: NS(occurrences=(row,))
    )
    with pytest.raises(ValueError, match="foreground"):
        tab.preview_changes()
    assert not tab.ready() and not editor.pkg.writes()


def test_conversion_captures_once_per_action_across_masters(
    editor, curve_shell, monkeypatch
):
    layer = editor.pkg.layer("A", "Regular")
    row = NS(glyph_name="A", layer=layer)
    selected = NS(occurrences=(row,))
    calls = []
    monkeypatch.setattr(
        editor.module.layer_selection,
        "capture",
        lambda *a, **k: calls.append(1) or selected,
    )
    curve_shell.preview_button.click()
    assert curve_shell.apply_button.isEnabled(), curve_shell.status.text()
    assert len(calls) == 1
    row.geometry_view = True
    curve_shell.apply_button.click()
    assert len(calls) == 2 and not editor.pkg.writes()
    assert not curve_shell.apply_button.isEnabled()


def test_conversion_ignores_unrelated_master_and_selection(
    editor, curve_shell, monkeypatch
):
    tab = curve_shell.operation_tabs[0]
    tab.all_masters.setChecked(False)
    tab.compatible.setChecked(False)
    reference = NS(glyph_name="A", layer=editor.pkg.layer("A", "Regular"))
    other = NS(glyph_name="B", layer=NS(isGeometryView=True))
    monkeypatch.setattr(
        editor.module.layer_selection,
        "capture",
        lambda *a, **k: NS(occurrences=(reference, other)),
    )
    tab.preview_changes()
    editor.pkg.layer("A", "Bold").shapes[0].contentLocked = True
    assert tab.ready()
