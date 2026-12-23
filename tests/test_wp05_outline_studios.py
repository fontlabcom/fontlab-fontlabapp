# this_file: tests/test_wp05_outline_studios.py
"""Original-panel embedding retains explicit auxiliary layers and close ownership."""

import importlib
import sys
from types import SimpleNamespace as NS

import pytest
from _studio_qt import assert_tabs_fit, studio_qt  # noqa: F401
from _contour_fakes import Package, NShape, square


@pytest.fixture
def composition(studio_qt, monkeypatch):  # noqa: F811
    from PySide6.QtWidgets import (
        QComboBox,
        QDialog,
        QLabel,
        QPushButton,
        QTableWidget,
        QTableWidgetItem,
        QDoubleSpinBox,
        QVBoxLayout,
        QWidget,
    )

    for key in (
        "fontlabapp.fontui.outline_studios",
        "fontlabapp.fontui.outline_group",
        "fontlabapp.fontui.raise_ascender",
    ):
        monkeypatch.delitem(sys.modules, key, raising=False)
    module = importlib.import_module("fontlabapp.fontui.outline_studios")
    pkg = Package()
    pkg.add("A", lambda log: [NShape([square(log)], log=log)])
    pkg.add("B", lambda log: [NShape([square(log)], log=log)])
    current = [pkg]
    calls = []

    class Panel(QDialog):
        def __init__(self, parent):
            super().__init__(parent)
            self.glyphs = [pkg.findName("B"), pkg.findName("A")]
            self.masters = list(pkg.masters)
            self.apply_button = QPushButton("Legacy apply", self)
            self.close_button = QPushButton("Close", self)
            self.reload_button = QPushButton("Reload", self)
            self.status = QLabel("ready", self)
            self.spin = QDoubleSpinBox(self)
            self.spin.setValue(10)
            self.subtitle = QLabel("2 glyphs: B, A", self)
            self.scope = QComboBox(self)
            self.scope.addItems(["Current master (Regular)", "All masters (2)"])
            self.table = QTableWidget(0, 2, self)
            self.layout_box = QVBoxLayout(self)
            self.layout_box.addWidget(self.table)
            self.fail_close = False
            self.refresh()

        def live_glyphs(self):
            package = current[0].fresh()
            return package, [package.findName(g.name) for g in self.glyphs]

        def chosen_masters(self):
            return ["Regular"]

        def options(self):
            return {"all_masters": tuple(self.masters)}

        def fill(self, plan):
            self.table.setRowCount(len(self.glyphs))
            for i, glyph in enumerate(self.glyphs):
                self.table.setItem(i, 0, QTableWidgetItem(glyph.name + " · Regular"))
                self.table.setItem(i, 1, QTableWidgetItem("10"))

        def refresh(self):
            self.fill(None)
            self.apply_button.setEnabled(True)

        def reload(self):
            calls.append("reload")
            self.refresh()

        def apply(self):
            calls.append("apply")
            self.status.setText("applied")

        def close(self):
            if self.fail_close:
                return False
            calls.append("close")
            return super().close()

    class Preview(QWidget):
        def load(self, *args):
            calls.append(("load", *args))

        def refresh(self):
            calls.append("preview refresh")

    preview = Preview()
    mappings = {
        label: Panel for specs in module.PANELS.values() for label, _, _ in specs
    }
    shell = module.fontui.outline_studio(
        "Align and Nudge",
        package=lambda: current[0].fresh(),
        font=lambda: object(),
        preview=lambda *a: preview,
        panels=mappings,
    )
    studio_qt.owned.append(shell)
    task = next(
        child for child in shell.children if isinstance(child, module.OutlineTask)
    )
    shell.tabs.setCurrentWidget(task.widget)
    yield NS(
        module=module,
        pkg=pkg,
        current=current,
        calls=calls,
        shell=shell,
        task=task,
        mappings=mappings,
        preview=preview,
        qt=studio_qt,
    )


@pytest.mark.parametrize("title, count", [("Align and Nudge", 4), ("Transform Studio", 3)])
def test_shared_preview_when_wrappers_change_then_each_action_applies(composition, title, count):
    c = composition
    shell = c.shell
    if title == "Transform Studio":
        shell = c.module.show(
            title, package=c.pkg.fresh, font=object, preview=lambda *a: c.preview,
            panels=c.mappings,
        )
        c.qt.owned.append(shell)
    for index in range(count):
        shell.tabs.setCurrentIndex(index)
        shell.preview_button.click()
        assert shell.apply_button.isEnabled(), shell.status.text()
        shell.apply_button.click()
        assert c.calls.count("apply") == index + 1


def test_native_task_when_inputs_target_or_font_change_then_refuse(composition):
    c = composition
    with pytest.raises(ValueError, match="Preview"):
        c.task.apply()
    c.shell.preview_button.click()
    assert c.task.ready()
    c.task.panel.spin.setValue(20)
    c.shell.apply_button.click()
    assert "apply" not in c.calls
    c.shell.preview_button.click()
    c.pkg.layer("A", "Regular").shapes[0].contours[0].nodes()[0].nodeState = 3
    assert not c.task.ready()
    c.shell.preview_button.click()
    c.shell.apply_button.click()
    assert c.calls.count("apply") == 1
    assert not c.task.ready()
    c.current[0] = Package()
    c.shell.preview_button.click()
    assert (
        "active font" in c.shell.status.text() or "Open a font" in c.shell.status.text()
    )


def test_task_page_when_built_then_selection_and_masters_are_inputs_and_bar_has_discard(composition):
    from PySide6.QtWidgets import QPushButton

    c = composition
    page, panel = c.task.page, c.task.panel
    assert sorted(page.areas) == ["inputs", "process"]
    for control in (panel.subtitle, panel.scope, c.task.selection_button):
        assert page.areas["inputs"].isAncestorOf(control)
        assert not panel.isAncestorOf(control)
    assert page.areas["process"].isAncestorOf(panel.table)
    assert panel.status.isHidden()
    shown = [b.text() for b in c.task.widget.findChildren(QPushButton) if not b.isHidden()]
    assert shown == ["Use font selection"]
    c.shell.preview_button.click()
    assert c.task.ready()
    c.shell.discard_button.click()
    assert not c.task.ready() and not c.shell.apply_button.isEnabled()
    c.task.selection_button.click()
    assert "reload" in c.calls


def test_moved_control_when_changed_after_preview_then_apply_refused(composition):
    """The masters list left the panel, but it still belongs to the accepted preview."""
    c = composition
    c.shell.preview_button.click()
    assert c.shell.apply_button.isEnabled()
    c.task.panel.scope.setCurrentIndex(1)
    assert not c.task.ready()
    c.shell.apply_button.click()
    assert "apply" not in c.calls
    c.shell.preview_button.click()
    c.shell.apply_button.click()
    assert c.calls.count("apply") == 1


def test_panel_status_when_plan_changes_then_shown_once_in_the_window(composition):
    c = composition
    panel = c.task.panel
    panel.status.setText("3 items on 1 layer")
    assert c.shell.status.text() == "3 items on 1 layer"

    def failing():
        panel.refresh()
        panel.status.setText("Error: selection unavailable")  # as OutlinePanel.reload

    panel.reload = failing
    c.shell.refresh_button.click()
    assert c.shell.status.text() == "Error: selection unavailable"


def test_status_when_tab_left_and_opened_again_then_last_text_stays(composition):
    c = composition
    c.shell.preview_button.click()
    c.task.discard()
    said = c.shell.status.text()
    assert "discarded" in said
    tabs = c.shell.tabs
    other = c.shell.add_page("Other")
    tabs.setCurrentIndex(tabs.indexOf(other.widget))
    tabs.setCurrentIndex(0)
    assert c.shell.status.text() == said


def test_native_task_when_rows_sort_then_activation_keeps_captured_layer(composition):
    c = composition
    c.shell.preview_button.click()
    c.task.panel.table.sortItems(0, c.qt.QtCore.Qt.AscendingOrder)
    c.task.panel.table.selectRow(0)
    assert ("load", "A", "Regular") in c.calls
    c.task.panel.table.clearSelection()
    c.task.row_chosen()
    c.task.studio.preview = None
    c.task.row_chosen()


def test_native_task_when_discard_then_refresh_and_inline_apply_safe(composition):
    c = composition
    c.shell.preview_button.click()
    c.shell.refresh_button.click()
    assert "Apply or revert" in c.shell.status.text()
    c.task.discard()
    c.shell.refresh_button.click()
    assert "reload" in c.calls
    c.task.panel.apply()
    assert "apply" not in c.calls
    assert c.task.panel.apply_button.isHidden()


def test_native_task_when_close_refused_then_owner_retained_for_retry(composition):
    c = composition
    c.task.panel.fail_close = True
    with pytest.raises(RuntimeError, match="refused Close"):
        c.task.close()
    assert not c.task._close_complete
    c.task.panel.fail_close = False
    c.task.close()
    assert c.task._close_complete
    c.task.close()


def test_native_composition_when_transform_then_all_seven_exact_tasks(composition):
    c = composition
    shell = c.module.show(
        "Transform Studio",
        package=lambda: c.pkg,
        font=lambda: object(),
        preview=lambda *a: None,
        panels=c.mappings,
    )
    c.qt.owned.append(shell)
    assert [shell.tabs.tabText(i) for i in range(shell.tabs.count())] == [
        "Transform",
        "Slant",
        "Smart slant",
        "Rotate && reflect",
        "Ascenders",
    ]
    assert shell.about.text()
    shell.tabs.setCurrentIndex(3)
    action = shell.tabs.currentWidget().findChild(c.module.QtGui.QComboBox, "operation")
    assert [action.itemText(i) for i in range(action.count())] == [
        "Rotate Selection",
        "Reflect Horizontally",
        "Reflect Vertically",
    ]
    tasks = [
        child for child in shell.children if isinstance(child, c.module.OutlineTask)
    ]
    assert len(tasks) == 6
    for i, task in enumerate(tasks[3:]):
        action.setCurrentIndex(i)
        assert not shell.apply_button.isEnabled()
        shell.preview_button.click()
        assert task.ready()
    action.setCurrentIndex(1)
    shell.apply_button.click()
    assert tasks[3].ready() and not tasks[4].ready() and tasks[5].ready()
    shell.tabs.setCurrentIndex(4)
    assert (
        "Each layer selection has its own Undo step" in shell.apply_button.statusTip()
    )
    shell.tabs.setCurrentIndex(0)
    assert "one Undo step" in shell.apply_button.statusTip()
    tasks[0].panel.status.setText("4 items on 2 layers")
    assert shell.status.text() == "4 items on 2 layers"
    shell.tabs.setCurrentIndex(4)
    assert shell.status.text() == "Ready."
    shell.tabs.setCurrentIndex(0)
    assert shell.status.text() == "4 items on 2 layers"


def test_quick_angle_when_clicked_without_preview_then_plans_and_applies_once(
    composition,
):
    """Live in 9.2.9835 the first click only said "Preview again after changing..."."""
    c = composition
    shell = c.module.show(
        "Transform Studio",
        package=lambda: c.pkg,
        font=lambda: object(),
        preview=lambda *a: None,
        panels=c.mappings,
    )
    c.qt.owned.append(shell)
    shell.tabs.setCurrentIndex(3)
    tasks = [
        child for child in shell.children if isinstance(child, c.module.OutlineTask)
    ]
    task, angles = tasks[3], []
    task.panel_class = type(
        "Counting",
        (task.panel_class,),
        {"apply": lambda panel: angles.append(panel.degrees.value())},
    )
    angle = c.module.QtGui.QDoubleSpinBox(task.panel)
    angle.setMaximum(360)
    task.panel.degrees = angle
    assert not task.ready()
    task.panel.apply_preset(45)
    assert angles == [45.0] and not task.ready()


def test_native_composition_when_constructor_fails_then_shell_closed(
    composition, monkeypatch
):
    c = composition
    original = c.module.fontui.app_shell
    made = []

    def shell(*args, **kwargs):
        result = original(*args, **kwargs)
        made.append(result)
        return result

    monkeypatch.setattr(c.module.fontui, "app_shell", shell)
    with pytest.raises(KeyError):
        c.module.show(
            "Align and Nudge",
            package=lambda: c.pkg,
            font=lambda: object(),
            preview=lambda *a: None,
            panels={},
        )
    assert made[0]._close_complete


def test_native_preview_when_view_load_fails_then_plan_not_accepted(composition):
    c = composition

    def fail(*args):
        raise RuntimeError("paint failed")

    c.preview.load = fail
    c.shell.preview_button.click()
    assert not c.task.ready()
    assert "paint failed" in c.shell.status.text()


def test_native_preview_when_panel_refuses_or_contains_error_then_not_accepted(
    composition,
):
    c = composition
    c.task.panel.refresh = lambda: c.task.panel.apply_button.setEnabled(False)
    c.shell.preview_button.click()
    assert not c.task.ready()

    def fail():
        c.task.panel.slot_error = "native planner refused"

    c.task.panel.refresh = fail
    c.shell.preview_button.click()
    assert not c.task.ready()
    assert "native planner refused" in c.shell.status.text()


@pytest.mark.parametrize("title", ["Align and Nudge", "Transform Studio"])
def test_menu_when_opened_then_real_panel_controls_have_help(
    composition, monkeypatch, title
):
    from fontlabapp.qt.help import missing_help
    import fontlabapp.core.scripting as scripting

    c = composition
    gui = c.module.QtGui

    class Dialog(gui.QDialog):
        palette = property(gui.QDialog.palette)

    class Combo(gui.QComboBox):
        currentIndex = property(gui.QComboBox.currentIndex)

    monkeypatch.setattr(gui, "QDialog", Dialog)
    monkeypatch.setattr(gui, "QComboBox", Combo)
    monkeypatch.setitem(
        sys.modules, "fly", NS(ap=NS(fontlab=NS()), qt=sys.modules["PythonQt"])
    )
    monkeypatch.setattr(scripting, "current_package", lambda *args: None)
    modules = [
        "fontlabapp.contours.panel.ui",
        "fontlabapp.contours.transform.ui",
        "fontlabapp.fontui.superaligner",
    ]
    modules.extend(
        f"fontlabapp.fontui.outline_routes.{name}"
        for _, name, _ in c.module.PANELS[title]
        if name
    )
    for key in modules:
        monkeypatch.delitem(sys.modules, key, raising=False)
    try:
        shell = c.module.show(
            title, package=lambda: c.pkg, font=lambda: object(), preview=lambda *a: None
        )
        c.qt.owned.append(shell)
        assert_tabs_fit(shell)
        for index in range(shell.tabs.count()):
            shell.tabs.setCurrentIndex(index)
            assert missing_help(shell.widget) == []
            if title == "Align and Nudge":
                c.qt.app.processEvents()
                for table in shell.tabs.currentWidget().findChildren(gui.QTableWidget):
                    assert table.horizontalHeader().length() <= table.viewport().width(), (
                        shell.tabs.tabText(index)
                    )
            for label in shell.tabs.currentWidget().findChildren(gui.QLabel):
                if label.text() in {
                    "Action",
                    "Raise by",
                    "Layers",
                    "Angle",
                    "Masters",
                    "Origin",
                    "Operation",
                    "Geometry",
                    "Align to",
                    "Pivot",
                    "Nudge x, y",
                    "Scale x, y",
                    "Move x, y",
                    "Skew, rotate",
                }:
                    assert label.statusTip(), label.text()
        assert shell.tabs.count() <= 6
        assert all(
            child.panel.subtitle.text()
            for child in shell.children
            if isinstance(child, c.module.OutlineTask)
        )
    finally:
        for key in modules:
            sys.modules.pop(key, None)


@pytest.mark.parametrize("size", [50, 500])
def test_embedded_rows_resolve_masters_at_most_once(composition, monkeypatch, size):
    c = composition
    panel = c.task.panel
    panel.glyphs = []
    for index in range(size):
        name = f"g{index}"
        c.pkg.add(name, lambda log: [NShape([square(log)], log=log)])
        panel.glyphs.append(c.pkg.findName(name))
    captures = []

    def chosen():
        captures.append(1)
        assert len(captures) <= 1
        return ["Regular"]

    monkeypatch.setattr(panel, "chosen_masters", chosen)
    panel.fill(None)
    assert panel.table.rowCount() == size
    for row in range(size):
        item = panel.table.item(row, 0)
        assert item.data(c.qt.QtCore.Qt.UserRole)[0] == item.text().split(" · ")[0]


def test_studio_cannot_preview_embedded_background_as_foreground(composition):
    c = composition
    layer = c.pkg.layer("A", "Regular")
    c.task.panel._backgrounds = {("A", "Regular"): NS(id=layer.id, isGeometryView=True)}
    with pytest.raises(ValueError, match="foreground"):
        c.task.preview()
    assert not c.task.ready()
    assert not any(call[0] == "load" for call in c.calls)


def test_preview_when_selection_changed_then_glyph_list_follows_it(composition):
    """The panel plans the glyphs of the selection that Preview captured."""
    task, seen = composition.task, []
    panel = task.panel
    captured = NS(occurrences=(NS(glyph=composition.pkg.findName("B")),))
    options = {**panel.options(), "selected_layers": {("B", "Regular")}}
    panel.options = lambda: options
    panel.capture_layers = lambda: captured

    def follow(selected):
        seen.append(selected)
        panel.glyphs = [row.glyph for row in selected.occurrences]

    panel._follow_selection = follow
    composition.shell.preview_button.click()
    assert seen == [captured]
    assert [row[0] for row in task.signature()[3]] == ["B"]
