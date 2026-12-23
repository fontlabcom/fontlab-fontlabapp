# this_file: tests/test_studio_kerning_proof.py
"""WP03 proof tabs keep exact symmetry staging, identities and writer failures."""

import importlib

import pytest
from _studio_pages import check_pages
from _studio_qt import assert_tabs_fit, isolated_studio_modules, studio_qt  # noqa: F401
from test_kerning_symmetry_native import fixture
from test_studio_kerning_studio import history_actions  # noqa: F401


def stage(package):
    from fontlabapp.studios.kerning_proof.stage import SymmetryStage

    return SymmetryStage(lambda: package)


def test_symmetry_when_previewed_then_no_write_and_apply_exact_plan(monkeypatch):
    package, kerns, history, _, names = fixture(monkeypatch)
    task = stage(package)
    report = task.preview()
    assert report["applied"] is False
    assert report["result"] == "Preview only; no kerning written."
    assert report["masters"][0]["mismatches"][0]["warning"]
    assert not history and task.ready()
    assert task.apply()["applied"]
    assert kerns["Light"].values[names[1], names[0]] == -17
    assert not task.ready()
    with pytest.raises(ValueError, match="Preview"):
        task.apply()


@pytest.mark.parametrize("change", ["pairs", "order", "identity", "font"])
def test_symmetry_when_stale_then_refuses_before_history(monkeypatch, change):
    package, kerns, history, _, names = fixture(monkeypatch)
    task = stage(package)
    task.preview()
    if change == "pairs":
        kerns["Bold"].values[names[0], names[1]] = -5
    elif change == "order":
        groups = kerns["Light"].groups
        groups["L"] = groups.pop("L")
    elif change == "identity":
        package.findName(names[0]).id += 1
    else:
        task.package = lambda: None
    with pytest.raises(ValueError, match="changed|font"):
        task.apply()
    assert not history


def test_symmetry_when_zero_or_noop_then_preserves_original_policy(monkeypatch):
    package, kerns, history, _, names = fixture(monkeypatch)
    kerns["Light"].values[names[0], names[1]] = 0
    task = stage(package)
    task.preview()
    assert task.apply()["applied"] and not kerns["Light"].values
    count = len(history)
    task.preview()
    assert not task.ready()
    assert not task.apply()["applied"] and len(history) == count


def test_symmetry_when_capture_or_write_fails_then_no_false_acceptance(monkeypatch):
    package, kerns, history, _, names = fixture(monkeypatch)
    task = stage(package)
    task.preview()
    package.findName = lambda name: None
    with pytest.raises(ValueError, match="target"):
        task.preview()
    assert not task.ready() and not history
    package, kerns, history, _, names = fixture(monkeypatch)
    kerns["Bold"].values[names[0], names[1]] = -10
    kerns["Bold"].fail = True
    task = stage(package)
    task.preview()
    with pytest.raises(RuntimeError, match="partially changed.*Undo"):
        task.apply()
    assert not task.ready() and len(history) == 2


def test_symmetry_when_deadline_or_missing_font_then_no_capture(monkeypatch):
    from fontlabapp.studios.kerning_proof import stage as module

    monkeypatch.setattr(module, "monotonic", lambda: 0)
    check = module.deadline_check()
    check()
    monkeypatch.setattr(module, "monotonic", lambda: 3)
    with pytest.raises(TimeoutError):
        check()
    with pytest.raises(ValueError, match="font"):
        stage(None).preview()


@pytest.fixture
def proof_qt(isolated_studio_modules, studio_qt):  # noqa: F811
    yield studio_qt


def test_proof_shell_when_opened_then_tabs_preview_actions_and_symmetry(
    monkeypatch, proof_qt
):
    package, kerns, history, _, names = fixture(monkeypatch)
    for kern in kerns.values():
        kern.get = lambda pair, kern=kern: kern.values.get(pair, 0)
    module = importlib.import_module("fontlabapp.studios.kerning_proof")
    shell = module.show(
        package=lambda: package, font=lambda: None, preview=lambda *args: None
    )
    proof_qt.owned.append(shell)
    assert [shell.tabs.tabText(i) for i in range(shell.tabs.count())] == [
        "Pairs",
        "Text",
        "Symmetry",
    ]
    assert shell.about.text()
    symmetry = shell.kerning_proof_tabs["Symmetry"]
    shell.tabs.setCurrentIndex(2)
    shell.apply_button.click()
    assert not history
    shell.preview_button.click()
    assert symmetry.stage.ready() and not history
    assert symmetry.table.rows
    shell.apply_button.click()
    assert kerns["Light"].values[names[1], names[0]] == -17
    assert not symmetry.stage.ready()
    shell.tabs.setCurrentIndex(1)
    assert not shell.apply_button.isEnabled()


def open_proof(monkeypatch, proof_qt, *, with_preview=True, empty=False):
    import fontlabapp.fontui as fontui
    from fontlabapp.studios.kerning_proof import show

    package, kerns, history, state, names = fixture(monkeypatch)
    for kern in kerns.values():
        kern.get = lambda pair, kern=kern: kern.values.get(pair, 0)
    package.ascender_value, package.descender_value = 800, -200
    from types import SimpleNamespace
    from PythonQt import QtGui

    path = QtGui.QPainterPath()
    path.addRect(0, 0, 500, 700)
    shape = SimpleNamespace(
        transform=QtGui.QTransform(),
        getContours=lambda: [SimpleNamespace(path=lambda: path)],
    )
    for name in names:
        package.findName(name).findLayer = lambda master: SimpleNamespace(
            isNull=False, shapes=[shape], advanceWidth=600
        )
    calls = []

    class Preview(proof_qt.modules.lifecycle.Owned):
        def set_layer(self, layer):
            calls.append(("layer", layer))

        def set_text(self, text):
            calls.append(("text", text))

        def set_view(self, **kwargs):
            calls.append(("view", kwargs))

        def refresh(self):
            calls.append(("refresh",))

        def highlight_pair(self, left, right):
            calls.append(("pair", left, right))

    def factory(font, parent, **kwargs):
        assert kwargs["read_only"] and not kwargs["controls"]
        return Preview(parent)

    monkeypatch.setattr(fontui, "metrics_preview", factory)
    shell = show(
        package=lambda: None if empty else package,
        font=lambda: object() if with_preview else None,
    )
    proof_qt.owned.append(shell)
    return shell, kerns, history, state, names, calls


def test_proof_when_opened_then_selection_and_help_on_every_tab(monkeypatch, proof_qt):
    from fontlabapp.qt.help import missing_help

    _kerning = importlib.import_module("fontlabapp.studios._kerning")

    monkeypatch.setattr(_kerning, "names_selected_names", lambda: ["a.sc", "v.sc"])
    shell, _, history, _, _, calls = open_proof(monkeypatch, proof_qt)
    assert_tabs_fit(shell)
    pairs, text, symmetry = shell.kerning_proof_tabs.values()
    assert pairs.text.text() == text.text.text() == "/a.sc/v.sc"
    assert pairs.ticked() == [("a.sc", "v.sc")] and not pairs.ready()
    assert [row[0] for row in text.rows] == ["a.sc", "v.sc"]
    assert ("text", "/a.sc/v.sc") in calls
    for index in range(shell.tabs.count()):
        shell.tabs.setCurrentIndex(index)
        assert missing_help(shell.tabs.widget(index)) == []
        assert shell.apply_button.statusTip().startswith(
            f"**{shell.apply_button.text()}**"
        )
    assert missing_help(shell.widget) == []
    tabs = list(shell.kerning_proof_tabs.values())
    check_pages(shell, tabs, ["process" if type(t).__name__ in ("SymmetryPanel",) else "inputs process" for t in tabs])
    symmetry.preview_changes()
    assert "a.sc" in symmetry.details.toPlainText()
    assert "–" in symmetry.table.rows[0][2][1]
    assert not history


def test_symmetry_when_opened_then_explains_pairs_and_hides_empty_report(
    monkeypatch, proof_qt
):
    shell, *_ = open_proof(monkeypatch, proof_qt)
    symmetry = shell.kerning_proof_tabs["Symmetry"]
    shell.tabs.setCurrentWidget(symmetry.widget)
    assert not symmetry.details.isVisible()
    assert "AV" in symmetry.subtitle.text() and "VA" in symmetry.subtitle.text()
    assert "Science Gothic" not in shell.preview_button.statusTip()
    shell.preview_button.click()
    assert symmetry.details.isVisible() and symmetry.details.toPlainText()
    symmetry.discard()
    assert not symmetry.details.isVisible()


def test_proof_when_one_glyph_then_prompt_for_pair(monkeypatch, proof_qt):
    _kerning = importlib.import_module("fontlabapp.studios._kerning")

    monkeypatch.setattr(_kerning, "names_selected_names", lambda: ["a.sc"])
    shell, _, history, _, _, _ = open_proof(monkeypatch, proof_qt)
    pairs = shell.kerning_proof_tabs["Pairs"]
    assert pairs.text.text() == "/a.sc"
    assert "two" in pairs.subtitle.text()
    assert not pairs.ticked() and not pairs.ready() and not history


def test_pairs_when_sorted_and_ticked_then_add_explicit_values_on_all_masters(
    monkeypatch, proof_qt
):
    shell, kerns, history, _, names, calls = open_proof(monkeypatch, proof_qt)
    panel = shell.kerning_proof_tabs["Pairs"]
    panel.text.setText("/a.sc/v.sc /w.sc/y.sc")
    panel.refresh()
    panel.grid.view.sortByColumn(0, proof_qt.QtCore.Qt.DescendingOrder)
    panel.grid.model.item(1, 0).setCheckState(proof_qt.QtCore.Qt.Unchecked)
    panel.mode.setCurrentIndex(1)
    panel.scope.setCurrentIndex(1)
    panel.value.setValue(5)
    assert panel.ticked() == [(names[0], names[1])]
    with pytest.raises(ValueError, match="Preview"):
        panel.apply()
    shell.preview_button.click()
    assert panel.ready() and not history
    shell.refresh_button.click()
    assert "Apply or revert" in shell.status.text()
    panel.grid.select("  ".join((names[0], names[1])), "Bold")
    assert ("pair", names[0], names[1]) in calls
    panel.value.setValue(6)
    assert not panel.ready()
    panel.value.setValue(5)
    shell.apply_button.click()
    assert kerns["Light"].values[names[0], names[1]] == -12
    assert kerns["Bold"].values[names[0], names[1]] == 5
    assert (names[2], names[3]) not in kerns["Bold"].values
    assert not panel.ready() and history
    panel.discard()


def test_pairs_when_controls_change_or_snapshot_stales_then_no_hidden_write(
    monkeypatch, proof_qt
):
    shell, kerns, history, _, names, _ = open_proof(
        monkeypatch, proof_qt, with_preview=False
    )
    panel = shell.kerning_proof_tabs["Pairs"]
    panel.text.setText("/a.sc/v.sc")
    panel.preview_changes()
    assert panel.ready()
    kerns["Light"].values[names[0], names[1]] = -22
    with pytest.raises(ValueError, match="stale"):
        panel.apply()
    assert not history and not panel.ready()
    panel.refresh()
    panel.preview_changes()
    panel.text.setText("/v.sc/a.sc")
    assert not panel.ready()
    panel.preview_changes()
    assert panel.ready()
    panel.apply()
    assert (names[1], names[0]) in kerns["Bold"].values


def test_pairs_when_no_font_or_capture_changes_then_no_accepted_plan(
    monkeypatch, proof_qt
):
    shell, _, history, _, _, _ = open_proof(
        monkeypatch, proof_qt, empty=True, with_preview=False
    )
    panel = shell.kerning_proof_tabs["Pairs"]
    panel.preview_changes()
    assert not panel.ready() and not history
    shell.kerning_proof_tabs["Text"].refresh()
    shell, _, _, _, _, _ = open_proof(monkeypatch, proof_qt)
    panel = shell.kerning_proof_tabs["Pairs"]
    from fontlabapp.kerning import selection

    original = selection.text_values

    def mutate(package, *args):
        values = original(package, *args)
        package.kerning("Light").values["a.sc", "v.sc"] = -88
        return values

    monkeypatch.setattr(selection, "text_values", mutate)
    with pytest.raises(ValueError, match="changed"):
        panel.refresh()
    assert panel.snapshot is None


def test_text_controls_and_symmetry_rows_keep_selected_layer_and_refresh_preview(
    monkeypatch, proof_qt
):
    shell, _, _, _, names, calls = open_proof(monkeypatch, proof_qt)
    panel = shell.kerning_proof_tabs["Text"]
    panel.text.setText("/a.sc/v.sc")
    panel.master.setCurrentIndex(0)
    panel.size.setValue(96)
    panel.kerned.setChecked(False)
    assert ("layer", "Light") in calls
    assert ("view", {"size": 96, "kerning": False}) in calls
    symmetry = shell.kerning_proof_tabs["Symmetry"]
    symmetry.preview_changes()
    symmetry.table.select("  ".join(names[:2]), "Light")
    assert ("pair", *names[:2]) in calls
    symmetry.apply()
    assert calls[-1] == ("refresh",)
    symmetry.refresh()
    assert not symmetry.table.rows and not symmetry.details.toPlainText()


def test_proof_when_preview_construction_fails_then_closes_shell(monkeypatch, proof_qt):
    import fontlabapp.fontui as fontui
    from fontlabapp.studios.kerning_proof import show

    created = []
    original = fontui.app_shell

    def factory(*args, **kwargs):
        shell = original(*args, **kwargs)
        created.append(shell)
        return shell

    def fail(*args):
        raise RuntimeError("preview failed")

    monkeypatch.setattr(fontui, "app_shell", factory)
    with pytest.raises(RuntimeError, match="preview failed"):
        show(package=lambda: None, font=lambda: None, preview=fail)
    assert created[0].closed


def test_symmetry_when_capture_changes_during_preview_then_rejects_plan(monkeypatch):
    from fontlabapp.studios.kerning_proof import stage as module

    package, kerns, history, _, names = fixture(monkeypatch)
    task = stage(package)
    original = module.native.capture
    calls = []

    def capture(*args):
        if calls:
            kerns["Light"].values[names[0], names[1]] = -18
        calls.append(True)
        return original(*args)

    monkeypatch.setattr(module.native, "capture", capture)
    with pytest.raises(ValueError, match="changed"):
        task.preview()
    assert not task.ready() and not history


def test_native_text_canvas_when_noncurrent_master_then_paints_exact_values(
    monkeypatch, proof_qt
):
    shell, _, history, _, _, _ = open_proof(monkeypatch, proof_qt)
    panel = shell.kerning_proof_tabs["Text"]
    panel.text.setText("/a.sc/v.sc")
    panel.master.setCurrentIndex(0)
    assert panel.rows[-1][3] == -17
    assert "Kerned gaps  1 · Total  -17 units" in shell.status.text()
    panel.canvas.resize(600, 240)
    image = panel.canvas.grab()
    assert not image.isNull() and panel.canvas.paint_error is None and not history
    panel.show_values.setChecked(False)
    assert not panel.canvas.grab().isNull()
    panel.kerned.setChecked(False)
    assert panel.rows[-1][3] == 0
    assert not panel.canvas.grab().isNull()
    panel.text.setText("")
    assert not panel.canvas.grab().isNull() and not panel.rows
    from fontlabapp.studios.kerning_proof.text import parse_text

    assert parse_text("A/unknown /a.sc //?", shell.package()) == ["uni65", "a.sc"]


def test_native_text_canvas_when_painter_or_owner_fails_then_cleanup_is_contained(
    monkeypatch, proof_qt
):
    from fontlabapp.studios.kerning_proof import text

    shell, _, _, state, _, _ = open_proof(monkeypatch, proof_qt)
    panel = shell.kerning_proof_tabs["Text"]
    state.package = None
    panel.canvas.grab()
    assert "no longer current" in panel.canvas.paint_error
    ended = []

    class Painter:
        def fillRect(self, *args):  # noqa: N802
            raise RuntimeError("paint failure")

        def end(self):
            ended.append(True)
            raise RuntimeError("end failure")

    monkeypatch.setattr(text.QtGui, "QPainter", lambda *args: Painter())
    panel.canvas.paintEvent(None)
    assert ended == [True] and panel.canvas.paint_error == "RuntimeError('end failure')"

    def fail(*args):
        raise RuntimeError("owner gone")

    monkeypatch.setattr(panel.tool, "say", fail)
    monkeypatch.setattr(text.QtGui, "QPainter", fail)
    panel.canvas.paintEvent(None)
    assert (
        panel.canvas.error_hook_failed
        and panel.canvas.paint_error == "RuntimeError('owner gone')"
    )


def test_text_pairs_when_value_columns_sorted_then_numeric_order_and_tick_identity(
    monkeypatch, proof_qt
):
    shell, kerns, _, _, names, _ = open_proof(monkeypatch, proof_qt, with_preview=False)
    kerns["Light"].values[names[0], names[1]] = -2
    kerns["Light"].values[names[2], names[3]] = -100
    panel = shell.kerning_proof_tabs["Pairs"]
    panel.text.setText("/a.sc/v.sc /w.sc/y.sc")
    panel.refresh()
    panel.grid.view.sortByColumn(1, proof_qt.QtCore.Qt.AscendingOrder)
    first_source = panel.grid.proxy.mapToSource(panel.grid.proxy.index(0, 0)).row()
    assert panel.pairs[first_source] == (names[2], names[3])
    panel.grid.model.item(first_source, 0).setCheckState(proof_qt.QtCore.Qt.Unchecked)
    assert panel.ticked() == [(names[0], names[1])]


def test_proof_when_source_getter_switches_then_all_plans_refuse_original_target(
    monkeypatch, proof_qt
):
    from types import SimpleNamespace
    from fontlabapp.studios.kerning_proof import show

    package, kerns, history, state, _ = fixture(monkeypatch)
    for kern in kerns.values():
        kern.get = lambda pair, kern=kern: kern.values.get(pair, 0)
    shell = show(package=lambda: state.package, font=lambda: None)
    proof_qt.owned.append(shell)
    symmetry = shell.kerning_proof_tabs["Symmetry"]
    symmetry.preview_changes()
    state.package = SimpleNamespace(id=99)
    with pytest.raises(ValueError, match="no longer current"):
        shell.package()
    with pytest.raises(ValueError, match="no longer current"):
        symmetry.apply()
    with pytest.raises(ValueError, match="no longer current"):
        shell.kerning_proof_tabs["Pairs"].refresh()
    assert not history


def test_text_pairs_when_no_write_and_preview_fails_then_no_false_apply_claim(
    monkeypatch, proof_qt
):
    shell, _, _, _, _, _ = open_proof(monkeypatch, proof_qt, with_preview=False)
    panel = shell.kerning_proof_tabs["Pairs"]
    panel.text.setText("/a.sc/v.sc")
    panel.refresh()
    panel.value.setValue(-50)
    panel.preview_changes()
    monkeypatch.setattr(panel.tool, "write", lambda *args: False)

    def fail(*args):
        raise RuntimeError("preview broken")

    monkeypatch.setattr(panel, "refresh", fail)
    with pytest.raises(
        RuntimeError, match="Kerning unchanged; preview failed"
    ) as error:
        panel.apply()
    assert "Undo" not in str(error.value)
    assert panel.accepted is None and panel.snapshot is None


def test_studio_pair_editor_routes_proof_tasks_with_five_tabs(monkeypatch, proof_qt):
    from PythonQt import QtGui
    from fontlabapp.qt.help import missing_help
    from fontlabapp.studios.kerning_studio import show

    package, kerns, history, state, names = fixture(monkeypatch)
    for kern in kerns.values():
        kern.get = lambda pair, kern=kern: kern.values.get(pair, 0)
    shell = show(package=lambda: state.package, font=lambda: None, consolidated=True)
    proof_qt.owned.append(shell)
    assert shell.tabs.count() == 5 and shell.about.text()
    shell.tabs.setCurrentIndex(3)
    task = shell.tabs.currentWidget().findChild(QtGui.QComboBox)
    assert [task.itemText(i) for i in range(task.count())] == [
        "Edit pairs",
        "Pairs from text",
        "Text proof",
        "Symmetry",
    ]
    task.setCurrentIndex(1)
    pairs = shell.kerning_proof_tabs["Pairs"]
    pairs.text.setText("/a.sc/v.sc")
    pairs.value.setValue(-60)
    shell.preview_button.click()
    assert pairs.ready() and shell.apply_button.isEnabled()
    shell.apply_button.click()
    assert kerns["Bold"].values[names[0], names[1]] == -60
    assert len(history) == 2
    task.setCurrentIndex(2)
    assert not shell.apply_button.isEnabled()
    assert shell.kerning_proof_tabs["Text"].master.count() == 2
    task.setCurrentIndex(3)
    shell.preview_button.click()
    assert shell.apply_button.text() == "Apply Symmetry"
    assert shell.apply_button.isEnabled()
    assert missing_help(shell.widget) == []
    state.package = type("Other", (), {"id": 99})()
    shell.apply_button.click()
    assert "original font" in shell.status.text()
    assert len(history) == 2


def test_filter_after_preview_never_applies_hidden_pairs(monkeypatch, proof_qt):
    shell, kerns, history, _, names, _ = open_proof(monkeypatch, proof_qt)
    pairs = shell.kerning_proof_tabs["Pairs"]
    pairs.text.setText("/a.sc/v.sc /w.sc/y.sc")
    pairs.value.setValue(-70)
    pairs.preview_changes()
    pairs.grid.filter_box.setText("w.sc")
    assert not pairs.ready()
    pairs.preview_changes()
    pairs.apply()
    assert kerns["Bold"].values == {(names[2], names[3]): -70}
    symmetry = shell.kerning_proof_tabs["Symmetry"]
    symmetry.preview_changes()
    symmetry.table.filter_box.setText("nothing")
    with pytest.raises(ValueError, match="filter"):
        symmetry.apply()
    assert len(history) == 2


def test_symmetry_hidden_or_failed_report_blocks_apply(monkeypatch, proof_qt):
    shell, _, history, _, _, _ = open_proof(monkeypatch, proof_qt)
    panel = shell.kerning_proof_tabs["Symmetry"]
    shell.tabs.setCurrentIndex(2)
    shell.preview_button.click()
    panel.table.filter_box.setText("nothing")
    assert not shell.apply_button.isEnabled()
    with pytest.raises(ValueError, match="filter"):
        panel.apply()
    panel.table.filter_box.clear()

    def fail(report):
        raise RuntimeError("display failed")

    monkeypatch.setattr(panel, "render", fail)
    shell.preview_button.click()
    assert not panel.stage.ready() and not history


def test_pairs_when_master_list_changes_before_refresh_refuse_partial_scope(
    monkeypatch, proof_qt
):
    shell, _, history, state, _, _ = open_proof(monkeypatch, proof_qt)
    panel = shell.kerning_proof_tabs["Pairs"]
    panel.text.setText("/a.sc/v.sc")
    panel.scope.setCurrentIndex(1)
    state.package.masters.reverse()
    with pytest.raises(ValueError, match="masters"):
        panel.preview_changes()
    assert not panel.ready() and not history


def test_pairs_when_preview_display_fails_then_clear_acceptance(monkeypatch, proof_qt):
    shell, _, history, _, _, _ = open_proof(monkeypatch, proof_qt)
    panel = shell.kerning_proof_tabs["Pairs"]
    panel.text.setText("/a.sc/v.sc")
    panel.preview_changes()

    def fail(text):
        raise RuntimeError("preview failed")

    monkeypatch.setattr(panel.tool.preview, "set_text", fail)
    with pytest.raises(RuntimeError, match="preview failed"):
        panel.preview_changes()
    assert not panel.ready() and not history


def test_studio_history_keeps_ticks_and_active_preview(
    monkeypatch, proof_qt, history_actions
):
    from unittest.mock import Mock
    from fontlabapp.studios.kerning_studio import show

    pkg, kerns, history, _, names = fixture(monkeypatch)
    pkg.ascender_value, pkg.descender_value = 800, -200
    for kern in kerns.values():
        kern.get = lambda pair, kern=kern: kern.values.get(pair, 0)
    shell = show(package=lambda: pkg, font=lambda: None, consolidated=True)
    proof_qt.owned.append(shell)
    pairs, text, symmetry = shell.kerning_proof_tabs.values()
    pairs.text.setText("/a.sc/v.sc /w.sc/y.sc /v.sc/y.sc")
    pairs.refresh()
    pairs.grid.model.item(1, 0).setCheckState(proof_qt.QtCore.Qt.Unchecked)
    pairs.grid.filter_box.setText("a.sc")
    pairs.preview_changes()
    symmetry.preview_changes()
    text.master.setCurrentIndex(0)
    text.kerned.setChecked(False)
    preview = text.tool.preview = Mock(
        spec=["set_layer", "set_text", "set_view", "refresh"]
    )
    history_actions["actionUndo"].triggered.emit()
    assert not pairs.ready() and not symmetry.stage.ready() and not history
    pairs.grid.filter_box.clear()
    assert pairs.ticked() == [names[:2], (names[1], names[3])]
    assert shell.kerning_studio.snapshot is not None, shell.status.text()
    assert not preview.method_calls


def test_pairs_when_nothing_to_list_then_bar_shows_the_hint(monkeypatch, proof_qt):
    shell, *_ = open_proof(monkeypatch, proof_qt)
    panel = shell.kerning_proof_tabs["Pairs"]
    panel.text.setText("/a.sc")
    shell.refresh_button.click()
    assert shell.status.text() == (
        "Type at least two adjacent glyphs, then press Refresh."
    )
    panel.text.setText("/a.sc/v.sc")
    shell.refresh_button.click()
    assert shell.status.text().startswith("Pairs ticked  1 of 1")
    assert "overrides class kerning" in shell.status.text()
    shell, *_ = open_proof(monkeypatch, proof_qt, empty=True, with_preview=False)
    shell.refresh_button.click()
    assert shell.status.text() == "Open a font first."


def test_proof_tabs_when_opened_again_then_keep_error_and_ready_plan(
    monkeypatch, proof_qt
):
    from fontlabapp.kerning import selection

    shell, *_ = open_proof(monkeypatch, proof_qt)
    pairs, _text, symmetry = shell.kerning_proof_tabs.values()

    def fail(*args):
        raise ValueError("no values")

    monkeypatch.setattr(selection, "text_values", fail)
    pairs.reload_view()
    error = shell.status.text()
    assert "no values" in error
    shell.tabs.setCurrentWidget(symmetry.widget)
    assert shell.status.text() == symmetry.subtitle.text()
    shell.preview_button.click()
    ready = shell.status.text()
    assert symmetry.stage.ready() and ready.startswith("Differences in kerning")
    shell.tabs.setCurrentWidget(pairs.widget)
    assert shell.status.text() == error
    shell.tabs.setCurrentWidget(symmetry.widget)
    assert shell.status.text() == ready


def test_discard_when_nothing_previewed_then_hidden_else_says_so(monkeypatch, proof_qt):
    from PythonQt import QtGui

    shell, *_ = open_proof(monkeypatch, proof_qt)
    pairs, _text, symmetry = shell.kerning_proof_tabs.values()

    def discard():
        found = shell.widget.findChildren(QtGui.QPushButton)
        return [b for b in found if b.text() == "Discard preview" and not b.isHidden()]

    pairs.text.setText("/a.sc/v.sc")
    shell.refresh_button.click()
    assert discard() == []
    shell.preview_button.click()
    assert len(discard()) == 1
    shell.tabs.setCurrentWidget(symmetry.widget)
    assert discard() == []
    shell.preview_button.click()
    (button,) = discard()
    button.click()
    assert shell.status.text() == "Preview discarded." and discard() == []


def test_studio_task_menu_when_changed_then_shows_the_text_of_each_task(
    monkeypatch, proof_qt
):
    from PythonQt import QtGui
    from fontlabapp.studios.kerning_studio import show

    package, kerns, *_ = fixture(monkeypatch)
    for kern in kerns.values():
        kern.get = lambda pair, kern=kern: kern.values.get(pair, 0)
    shell = show(package=lambda: package, font=lambda: None, consolidated=True)
    proof_qt.owned.append(shell)
    pairs, _text, symmetry = shell.kerning_proof_tabs.values()
    shell.tabs.setCurrentIndex(3)
    edit = shell.status.text()
    task = shell.tabs.currentWidget().findChild(QtGui.QComboBox)
    task.setCurrentIndex(1)
    assert shell.status.text() == pairs.count_label.text() != edit
    task.setCurrentIndex(3)
    assert shell.status.text() == symmetry.subtitle.text()
    shell.preview_button.click()
    ready = shell.status.text()
    task.setCurrentIndex(0)
    assert shell.status.text() == edit
    task.setCurrentIndex(3)
    assert shell.status.text() == ready
