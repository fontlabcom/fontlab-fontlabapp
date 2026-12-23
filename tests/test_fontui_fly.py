# this_file: tests/test_fontui_fly.py
"""FlyWidget, its two windows, the page areas, the shared inputs and the TText row (real Qt)."""

import importlib
import sys
from types import SimpleNamespace as NS

import pytest
from _studio_qt import QtCore, gui_namespace
from _tmetrics_fakes import EditableFont

PREFIXES = ("fontlabapp.fontui.", "fontlabapp.studios.")


@pytest.fixture
def fly(monkeypatch):
    """The Fly modules bound to real Qt; every opened widget is closed at the end."""
    saved = {n: m for n, m in sys.modules.items() if n.startswith(PREFIXES)}
    for name in saved:
        del sys.modules[name]
    monkeypatch.setitem(
        sys.modules, "PythonQt", NS(QtCore=QtCore, QtGui=gui_namespace())
    )
    names = ("fly", "fly_page", "fly_windows", "ttext", "ttext_bar", "ttext_model")
    space = NS(**{n: importlib.import_module(f"fontlabapp.fontui.{n}") for n in names})
    space.owned = []
    space.keep = lambda item: space.owned.append(item) or item
    yield space
    for item in reversed(space.owned):
        if not item.closed:
            item.close()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    for name in [n for n in sys.modules if n.startswith(PREFIXES)]:
        del sys.modules[name]
    sys.modules.update(saved)
    for name, module in saved.items():
        parent, _, leaf = name.rpartition(".")
        if parent in sys.modules:
            setattr(sys.modules[parent], leaf, module)


PACKAGE = NS(id=1, masters=["Thin", "Bold"], defaultMaster="Bold")


def tool(fly, *titles, package=lambda: PACKAGE, preview=None, extras=()):
    class Tool(fly.fly.FlyWidget):
        def build(self):
            self.made = [self.add_page(title) for title in titles]
            for index in extras:
                self.made[index].extras.addWidget(
                    fly.fly.QtGui.QLabel("More", self.made[index].widget)
                )

    return fly.keep(Tool("Tool", preview, package=package))


# --- tabs, areas and the action bar -------------------------------------------------
def test_strip_when_one_page_then_hidden_and_with_two_titles_mirrored(fly):
    one = tool(fly, "Only")
    assert one.strip.isHidden() and one.head.isHidden()
    two = tool(fly, "Round", "A & B")
    assert [two.strip.tabText(i) for i in range(2)] == ["Round", "A && B"]
    assert not two.strip.isHidden() and two.tabs.tabBar().isHidden()
    two.strip.setCurrentIndex(1)
    assert two.tabs.currentIndex() == 1
    two.tabs.setCurrentIndex(0)
    assert two.strip.currentIndex() == 0
    two.tabs.setTabText(1, "Scale")
    assert two.strip.tabText(1) == "Scale"


def test_page_when_areas_used_then_only_these_exist_in_order(fly):
    page = tool(fly, "One").made[0]
    assert list(page.areas) == ["process"]
    page.extras.addWidget(fly.fly.QtGui.QLabel("x"))
    page.inputs.addWidget(fly.fly.QtGui.QLabel("y"))
    order = [page.splitter.widget(i) for i in range(page.splitter.count())]
    assert order == [page.areas[n] for n in ("inputs", "process", "extras")]


def test_sidebar_when_toggled_then_only_extras_hide_and_only_where_present(fly):
    app = tool(fly, "With", "Without", extras=(0,))
    with_extras, without = app.made
    assert not app.sidebar.isHidden()
    app.sidebar.click()
    assert with_extras.areas["extras"].isHidden()
    assert not with_extras.areas["process"].isHidden()
    app.tabs.setCurrentIndex(1)
    assert app.sidebar.isHidden() and "extras" not in without.areas


def test_more_buttons_when_tab_changes_then_only_the_current_ones_show(fly):
    app = tool(fly, "One", "Two")
    export = fly.fly.QtGui.QPushButton("Export", app.widget)
    app.set_actions(app.made[0], more=[export])
    app.set_actions(app.made[1], refresh=lambda: None)
    assert not export.isHidden() and app.refresh_button.isHidden()
    app.tabs.setCurrentIndex(1)
    assert export.isHidden() and not app.refresh_button.isHidden()


def test_more_button_when_its_condition_changes_then_update_actions_shows_it(fly):
    app = tool(fly, "One", preview=None)
    export, state = fly.fly.QtGui.QPushButton("Export", app.widget), {"rows": 0}
    app.set_actions(app.made[0], more=[(export, lambda: state["rows"] > 0)])
    assert export.isHidden()
    state["rows"] = 1
    app.update_actions()
    assert not export.isHidden()


def test_preview_when_a_tab_does_not_use_it_then_hidden_only_there(fly):
    app = tool(fly, "Glyphs", "Names", preview="tglyph")
    app.made[1].uses_preview = False
    app.tabs.setCurrentIndex(1)
    assert app.preview_box.isHidden()
    app.tabs.setCurrentIndex(0)
    assert not app.preview_box.isHidden()


def test_page_when_it_is_any_object_with_areas_then_the_preview_stays(fly):
    app = tool(fly, "Glyphs", preview="tglyph")
    app._pages[app.made[0].widget] = NS(areas={}, show_extras=print)
    app._show_head()
    assert not app.preview_box.isHidden()


def blue(app):
    buttons = app.widget.window().findChildren(app.apply_button.__class__)
    return [button.text() for button in buttons if button.isDefault()]


def test_primary_when_tab_changes_then_exactly_its_main_button_is_blue(fly):
    app = tool(fly, "Write", "Report", "Plain")
    export = fly.fly.QtGui.QPushButton("Export", app.widget)
    app.set_actions(app.made[0], apply=lambda: None, apply_label="Round")
    app.set_actions(app.made[1], more=[export], primary=export)
    app.set_actions(app.made[2], refresh=lambda: None, primary=None)
    assert blue(app) == ["Round"]
    app.tabs.setCurrentIndex(1)
    assert blue(app) == ["Export"]
    app.tabs.setCurrentIndex(2)
    assert blue(app) == []


def test_set_primary_when_used_outside_a_fly_then_one_blue_button(fly):
    from fontlabapp.qt.polish import set_primary

    gui = fly.fly.QtGui
    dialog = gui.QDialog()
    first, second = (gui.QPushButton(text, dialog) for text in ("One", "Two"))
    assert set_primary(first) is first and first.isDefault()
    set_primary(second)
    assert second.isDefault() and not first.isDefault() and not first.autoDefault()
    set_primary(second, False)
    assert not second.isDefault()


def test_action_bar_when_built_then_main_action_is_last(fly):
    app = tool(fly, "One")
    order = [app.action_bar.indexOf(getattr(app, f"{n}_button"))
             for n in ("about", "refresh", "preview", "close", "apply")]  # fmt: skip
    assert order == sorted(order) and order[-1] == app.action_bar.count() - 1


def test_no_font_when_refreshed_with_font_then_pages_built(fly):
    state = NS(package=None)
    app = tool(fly, "One", "Two", package=lambda: state.package)
    assert app.tabs.count() == 1 and app.status.text() == "Open a font first."
    app.refresh_button.click()
    assert app.tabs.count() == 1 and not hasattr(app, "made")
    state.package = PACKAGE
    app.refresh_button.click()
    assert [app.tabs.tabText(i) for i in range(app.tabs.count())] == ["One", "Two"]
    assert app.children == app.made and app.status.text() == "Ready."


def test_page_root_when_added_by_tab_spec_then_page_known_and_closed(fly):
    page = fly.fly_page.FlyPage(None)
    page.extras.addWidget(fly.fly.QtGui.QLabel("x", page.widget))
    app = fly.keep(fly.fly.FlyWidget("T", package=lambda: PACKAGE))
    app.add_tab(NS(title="A", build=lambda shell: page.widget))
    assert not app.sidebar.isHidden()
    app.close()
    assert page.closed


# --- the windows ---------------------------------------------------------------------
def test_palette_when_shown_then_widget_is_the_tool_window(fly):
    app = tool(fly, "One")
    palette = fly.fly_windows.FlyPalette(app)
    assert palette.show() is app
    assert app.widget.isVisible() and app.widget.windowTitle() == "Tool"
    assert app.widget.windowType() == QtCore.Qt.Tool
    app.widget.close()
    assert app.closed


@pytest.mark.parametrize("result, accepted", [(None, True), ("x", True), (False, False)])
def test_dialog_when_action_runs_then_result_decides(fly, result, accepted):
    app = tool(fly, "One")
    app.set_actions(app.made[0], apply=lambda: result, ready=lambda: True)
    dialog = fly.fly_windows.FlyDialog(app)
    QtCore.QTimer.singleShot(0, app.apply_button.click)
    QtCore.QTimer.singleShot(50, app.close_button.click)
    assert dialog.exec_() is accepted
    assert dialog.result == (result if accepted else None)
    assert app.closed


def test_dialog_when_action_fails_then_stays_open_with_error(fly):
    app = tool(fly, "One")

    def fail():
        raise ValueError("No room")

    app.set_actions(app.made[0], apply=fail, ready=lambda: True)
    dialog = fly.fly_windows.FlyDialog(app)
    app.apply_button.click()
    assert not dialog.accepted and app.status.text() == "Error: No room"
    assert app.close_button.text() == "Cancel" and app.apply_button.isDefault()
    dialog.close()


# --- the inputs ----------------------------------------------------------------------
def test_glyph_input_when_named_then_list_count_and_callbacks_follow(fly):
    seen = []
    page = tool(fly, "One").made[0]
    glyphs = page.add_glyphs(
        read_selection=lambda: ["a", "b.sc"],
        on_change=lambda: seen.append("change"),
        on_current=seen.append,
    )
    glyphs.button.click()
    assert glyphs.names() == ["a", "b.sc"] and glyphs.caption.text() == "Glyphs (2)"
    glyphs.view.setCurrentRow(1)
    assert seen == ["change", "b.sc"]


def test_glyph_input_when_selection_empty_or_fails_then_said_and_kept(fly):
    app = tool(fly, "One")
    glyphs = app.made[0].add_glyphs(read_selection=list)
    glyphs.set_names(["a"])
    glyphs.button.click()
    assert app.status.text() == "Select glyphs in the Font window first."

    def fail():
        raise RuntimeError("busy")

    glyphs.read_selection = fail
    glyphs.button.click()
    assert app.status.text() == "Error: busy" and glyphs.names() == ["a"]


def masters(fly, mode, seen):
    control = tool(fly, "One").made[0].add_masters(
        mode=mode, on_change=lambda: seen.append("change"), on_current=seen.append
    )
    control.set_masters(["Thin", "Bold", "Black"], current="Bold")
    assert seen == [] and control.current() == "Bold"
    return control


def test_masters_when_ticks_then_ticked_are_changed_and_all_follows(fly):
    seen = []
    control = masters(fly, "ticks", seen)
    assert control.names() == ["Bold"]
    control.all_box.click()
    assert control.names() == ["Thin", "Bold", "Black"] and seen == ["change"]
    control.view.item(0).setCheckState(QtCore.Qt.Unchecked)
    assert control.names() == ["Bold", "Black"] and not control.all_box.isChecked()
    assert seen == ["change", "change"]
    control.set_current("Thin")
    assert seen[2:] == ["Thin"] and control.names() == ["Bold", "Black"]


def test_masters_when_one_or_all_then_highlight_or_every_master(fly):
    seen = []
    control = masters(fly, "one or all", seen)
    control.set_current("Black")
    assert control.names() == ["Black"] and seen == ["Black", "change"]
    control.all_box.click()
    assert control.every() and control.names() == ["Thin", "Bold", "Black"]
    control.set_current("Thin")
    assert seen == ["Black", "change", "change", "Thin"]


def test_masters_when_one_then_no_all_box_and_bad_mode_refused(fly):
    control = masters(fly, "one", [])
    assert control.all_box.isHidden() and control.names() == ["Bold"]
    with pytest.raises(ValueError):
        fly.fly_page.MasterInput(None, mode="many")


@pytest.mark.parametrize("mode", ["ticks", "one or all"])
def test_masters_when_font_master_changes_then_followed_until_user_chooses(fly, mode):
    seen = []
    control = tool(fly, "One").made[0].add_masters(
        mode=mode, on_change=lambda: seen.append(1)
    )
    names = ["Thin", "Bold", "Black"]
    control.follow(names, "Bold")
    assert (control.current(), control.names()) == ("Bold", ["Bold"])
    control.follow(names, "Thin")
    assert (control.current(), control.names()) == ("Thin", ["Thin"])
    if mode == "ticks":
        control.tick(["Bold", "Black"])
    else:
        control.set_current("Black")
    chosen = control.names()
    control.follow(names, "Bold")
    assert control.names() == chosen and seen == [1]
    control.follow(["Thin", "Bold"], "Bold")
    assert control.names() == ["Bold"]


# --- the preview and its row ---------------------------------------------------------
def preview(fly, mode):
    app = tool(fly, "One", preview="tglyph" if mode == "glyph" else "tmetrics")
    view = fly.ttext.TText(EditableFont(), app.preview_box, mode=mode)
    app.set_preview(view)
    return app, view, app.bar


def test_bar_when_typed_then_view_shows_text_and_keeps_masters(fly):
    app, view, bar = preview(fly, "text")
    bar.field.insert("ab")
    assert [line.text for line in view.lines_model.lines] == ["ab"]
    view.set_text("b")
    assert bar.field.text() == "b"


def test_bar_when_masters_chosen_then_one_line_for_each(fly, monkeypatch):
    app, view, bar = preview(fly, "text")
    monkeypatch.setattr(bar, "_known", lambda: ["Thin", "Bold"])
    view.set_text("a")
    items = [bar.masters.itemText(i) for i in range(bar.masters.count())]
    assert items == ["Current master", "All masters", "Thin", "Bold"]
    bar.masters.setCurrentIndex(1)
    bar.masters.activated.emit(1)
    assert [line.layer for line in view.lines_model.lines] == ["Thin", "Bold"]
    bar.masters.setCurrentIndex(3)
    bar.masters.activated.emit(3)
    assert [line.layer for line in view.lines_model.lines] == ["Bold"]
    assert bar.masters.currentText() == "Bold"


def test_view_menu_when_chosen_then_style_and_ticks_follow(fly):
    app, view, bar = preview(fly, "text")
    bar.actions["outline", "contour"].trigger()
    bar.actions["nodes", None].trigger()
    assert view.style.outline == "contour" and view.style.nodes
    view.set_style(fill="none", nodes=False)
    assert bar.actions["fill", "none"].isChecked()
    assert not bar.actions["nodes", None].isChecked()


def test_bar_when_glyph_mode_then_field_and_masters_hidden(fly):
    app, view, bar = preview(fly, "glyph")
    view.load("a")
    assert bar.field.isHidden() and bar.masters.isHidden()
    assert not bar.menu_button.isHidden()
    view.set_text("a")
    assert not bar.field.isHidden() and bar.readout.isHidden()


def test_text_view_when_glyph_double_clicked_then_alone_and_escape_returns(fly):
    app, view, bar = preview(fly, "text")
    fly.fly_windows.FlyPalette(app).show()
    view.set_text("A")
    layout, hit = view.text_layout, view.lines_model.item_at
    x, y = next((x, y) for x in range(0, 600, 5) for y in range(0, 200, 5)
                if hit(layout, x, y) == 0)  # fmt: skip
    view.double_click(x, y, QtCore.Qt.LeftButton)
    assert view.mode == "glyph" and view.model.name == "A"
    assert view.key_press(QtCore.Qt.Key_Escape) and view.mode == "text"


def test_fly_when_closed_then_preview_bar_and_pages_closed(fly):
    app, view, bar = preview(fly, "text")
    app.close()
    assert view.closed and bar.closed and app.made[0].closed and app.children == []


# --- the first size of the window --------------------------------------------------
@pytest.fixture
def screen(fly, monkeypatch):
    def use(width, height, menu_bar=0):
        area = QtCore.QRect(0, menu_bar, width, height - menu_bar)
        full = QtCore.QRect(0, 0, width, height)
        windows = importlib.import_module("fontlabapp.fontui.fly_windows")
        host = NS(screen=lambda: NS(availableGeometry=area, geometry=full))
        monkeypatch.setattr(windows, "_main_window", lambda: host)
        monkeypatch.setattr(windows, "available_geometry", lambda widget: area)

    return use


def opened(fly, app):
    fly.fly_windows.FlyPalette(app).show()
    return app.widget.width(), app.widget.height()


def test_size_when_preview_then_5_to_3_and_70_percent_of_the_whole_screen(fly, screen):
    screen(2560, 1440, menu_bar=40)
    app, _view, _bar = preview(fly, "text")
    assert opened(fly, app) == (1680, 1008)


def test_size_when_screen_narrow_then_width_fits_and_stays_5_to_3(fly, screen):
    screen(1080, 1920)
    app, _view, _bar = preview(fly, "text")
    width, height = opened(fly, app)
    assert 1070 <= width <= 1080, "the window frame also fits on the screen"
    assert height == 648


def test_size_when_no_preview_then_small_unless_the_tool_says_big(fly, screen):
    screen(2560, 1440)
    small = tool(fly, "Round")
    width, height = opened(fly, small)
    assert width < 800 and height < 500, "a small tool fits its controls"
    big = tool(fly, "Round")
    big.big = True
    assert opened(fly, big) == (1680, 1008)


def test_size_when_preview_but_told_small_then_fits_the_content(fly, screen):
    screen(2560, 1440)
    app, _view, _bar = preview(fly, "text")
    app.big = False
    assert opened(fly, app)[1] < 1008


# --- what a tab keeps ---------------------------------------------------------------
def test_status_when_tab_changes_then_each_tab_shows_its_own_text(fly):
    app = tool(fly, "One", "Two")
    fly.fly_windows.FlyPalette(app).show()
    app.set_status("12 pairs change")
    app.set_status("3 glyphs differ", app.made[1])
    assert app.status.text() == "12 pairs change", "the other tab only remembers"
    app.tabs.setCurrentIndex(1)
    assert app.status.text() == "3 glyphs differ"
    app.tabs.setCurrentIndex(0)
    assert app.status.text() == "12 pairs change"


def test_page_when_opened_then_its_hook_runs_once(fly):
    app, seen = tool(fly, "One", "Two"), []
    app.made[1].on_shown = lambda: seen.append("two")
    app.tabs.setCurrentIndex(1)
    app.set_status("Done")
    assert seen == ["two"]


def test_main_action_when_it_is_an_own_button_then_last_and_keeps_its_place(fly):
    app = tool(fly, "One")
    export, check = (fly.fly.QtGui.QPushButton(t, app.widget) for t in ("Export", "Check"))
    for _again in range(2):
        app.set_actions(
            app.made[0], refresh=print, more=(export, check), primary=check
        )
    bar = app.action_bar
    last = bar.itemAt(bar.count() - 1).widget()
    assert last is check and check.isDefault()
    assert bar.indexOf(export) == bar.indexOf(app.refresh_button) - 1


def test_masters_when_followed_then_none_and_all_are_kept(fly):
    none = fly.keep(fly.fly_page.MasterInput(None, mode="ticks", start="none"))
    none.follow(["Thin", "Bold"], "Bold")
    assert none.names() == []
    none.follow(["Thin", "Bold", "Black"], "Thin")
    assert none.names() == [], "Refresh does not tick a target the user did not choose"
    none.tick(["Thin", "Bold", "Black"])
    none.follow(["Thin", "Bold", "Black", "Wide"], "Thin")
    assert none.names() == ["Thin", "Bold", "Black", "Wide"]
    with pytest.raises(ValueError, match="start"):
        fly.fly_page.MasterInput(None, start="all")


def test_note_when_kerning_fails_then_a_sentence_and_the_error_in_the_tooltip(fly):
    palette = importlib.import_module("fontlabapp.fontui._canvas_palette")
    label = palette._quiet_label(None)
    label.setText("kerning not compiled: <features>:551:6: too slow; unknown glyph name /x")
    assert label.text() == (
        "Shown without kerning: it could not be compiled. unknown glyph name /x"
    )
    assert "551" in label.toolTip()
    label.close()


# --- findings of the review ----------------------------------------------------------
def test_bar_when_typed_after_a_master_was_chosen_then_master_and_label_stay(fly):
    app, view, bar = preview(fly, "text")
    view.set_lines([fly.ttext_model.Line("a", layer="Bold", label="Mine")])
    bar.field.setText("")
    bar.field.insert("ab")
    line = view.lines_model.lines[0]
    assert (line.text, line.layer, line.label) == ("ab", "Bold", "Mine")


def test_masters_when_lines_differ_then_every_line_stays(fly, monkeypatch):
    app, view, bar = preview(fly, "text")
    monkeypatch.setattr(bar, "_known", lambda: ["Thin", "Bold"])
    view.set_lines([fly.ttext_model.Line("a", label="One"), fly.ttext_model.Line("b")])
    bar.masters.setCurrentIndex(3)
    bar.masters.activated.emit(3)
    lines = view.lines_model.lines
    assert [(i.text, i.layer, i.label) for i in lines] == [("a", "Bold", "One"), ("b", "Bold", "")]


@pytest.mark.parametrize("call", ["follow", "refresh"])
def test_escape_when_font_changed_in_glyph_mode_then_text_is_read_again(fly, call):
    app, view, bar = preview(fly, "text")
    view.set_text("A")
    view.load("A")
    view.font.ufo["A"].width = 999
    getattr(view, call)()
    assert view.key_press(QtCore.Qt.Key_Escape)
    assert view.lines_model.placed[0].cell.width == 999


@pytest.mark.parametrize("mode", ["text", "glyph"])
def test_set_font_when_called_then_both_modes_show_it(fly, mode):
    app, view, bar = preview(fly, mode)
    view.set_text("A") if mode == "text" else view.load("A")
    other = EditableFont()
    other.ufo["A"].width = 777
    view.set_font(other)
    assert view.mode == mode and view.font is view.model.font is view.lines_model.font is other
    if mode == "glyph":
        assert view.model.data.width == 777
        view.set_text("A")
    assert view.lines_model.placed[0].cell.width == 777


def test_text_field_when_return_then_dialog_button_not_pressed(fly):
    gui, pressed = fly.fly.QtGui, []
    dialog = gui.QDialog()
    layout = gui.QVBoxLayout(dialog)
    field = importlib.import_module("fontlabapp.fontui._text_field").text_field(dialog)
    button = gui.QPushButton("Apply", dialog)
    button.setDefault(True)
    button.clicked.connect(lambda *args: pressed.append("apply"))
    field.returnPressed.connect(lambda *args: pressed.append("field"))
    for widget in (field, button):
        layout.addWidget(widget)
    dialog.show()
    event = fly.fly.QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Return, QtCore.Qt.NoModifier)
    QtCore.QCoreApplication.sendEvent(field, event)
    dialog.close()
    assert pressed == ["field"]


def test_primary_when_not_given_then_first_offered_action(fly):
    app = tool(fly, "One", "Two", "Three")
    app.set_actions(app.made[0], refresh=print)
    app.set_actions(app.made[1], refresh=print, preview=print)
    app.set_actions(app.made[2], refresh=print, primary=None)
    seen = []
    for index in range(3):
        app.tabs.setCurrentIndex(index)
        seen.append(blue(app))
    assert seen == [["Refresh"], ["Preview Changes"], []]


def test_status_when_ready_sets_it_then_no_endless_loop(fly):
    app, calls = tool(fly, "One"), []

    def ready():
        calls.append(1)
        app.set_status("Open a font first.")
        return False

    app.set_actions(app.made[0], apply=print, ready=ready)
    del calls[:]
    app.set_status("Hello")
    assert len(calls) == 1


def test_visible_when_it_fails_then_said_and_apply_off(fly):
    app = tool(fly, "One")
    button = fly.fly.QtGui.QPushButton("Clear", app.widget)

    def visible():
        raise KeyError("gone")

    app.set_actions(app.made[0], apply=print, ready=lambda: False, more=[(button, visible)])
    assert "gone" in app.status.text()
    assert button.isHidden() and not app.apply_button.isEnabled()


def test_dialog_when_history_refused_then_stays_open(fly, monkeypatch):
    history = importlib.import_module("fontlabapp.core.history.glyphs")
    guards = importlib.import_module("fontlabapp.core.edit_guards")

    def refuse(*args, **kwargs):
        raise ValueError("The glyph is open.")

    monkeypatch.setattr(guards, "require_history_scope", refuse)
    app = tool(fly, "One")
    write = lambda: app.history("Move", [1], print, layers=[1])  # noqa: E731
    app.set_actions(app.made[0], apply=write, ready=lambda: True)
    dialog = fly.fly_windows.FlyDialog(app)
    app.apply_button.click()
    assert not dialog.accepted and app.status.text() == "The glyph is open."
    app.set_actions(app.made[0], apply=lambda: None, ready=lambda: True)
    app.apply_button.click()
    assert dialog.accepted, "an action that returns nothing still confirms"
    dialog.close()
    assert history is not None


def test_slot_when_it_raises_then_said_in_the_bar(fly):
    app = tool(fly, "One")
    box = fly.fly.QtGui.QCheckBox("Box", app.widget)

    def fails(*args):
        raise TypeError("bad native value")

    app.connect(box.toggled, fails)
    box.setChecked(True)
    assert app.status.text() == "Error: bad native value"
    app.set_status("")
    app.made[0].connect(box.released, fails)
    box.released.emit()
    assert app.status.text() == "Error: bad native value"


def test_keys_when_window_asks_for_them_then_escape_closes_and_return_presses(fly):
    app, done = tool(fly, "One"), []
    app.set_actions(app.made[0], refresh=lambda: done.append(1))
    fly.fly_windows.FlyPalette(app).show()
    assert not app.window_key(QtCore.Qt.Key_Escape), "a studio keeps staged edits"
    assert not app.window_key(QtCore.Qt.Key_Return)
    app.return_presses = True
    fly.fly_windows.FlyPalette(app, escape=True)
    assert app.window_key(QtCore.Qt.Key_Return) and done == [1]
    event = fly.fly.QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier)
    QtCore.QCoreApplication.sendEvent(app.widget, event)
    assert app.closed


def test_no_font_when_build_fails_twice_then_no_pages_left_over(fly):
    fonts, fail = [None], [True]
    app = tool(fly, "A", package=lambda: fonts[0])
    build = type(app).build

    def broken(self):
        build(self)
        if fail[0]:
            raise ValueError("cannot read")

    type(app).build = broken
    sizes = []
    app.on_rebuilt = lambda: sizes.append(1)
    fonts[0] = PACKAGE
    for _ in range(2):
        app.refresh_button.click()
        assert app.tabs.count() == 1 and "cannot read" in app.status.text()
    fail[0] = False
    app.refresh_button.click()
    assert [app.tabs.tabText(i) for i in range(app.tabs.count())] == ["A"]
    assert sizes == [1], "the window is sized once for its pages"


def test_no_font_when_build_sets_its_own_preview_then_it_shows_after_refresh(fly):
    fonts = [None]
    app = tool(fly, "A", package=lambda: fonts[0])
    build = type(app).build

    def with_drawing(self):
        build(self)
        self.set_preview(fly.fly.QtGui.QLabel("Drawing"))
        self.preview_box.show()

    type(app).build = with_drawing
    fonts[0] = PACKAGE
    app.refresh_button.click()
    assert not app.preview_box.isHidden()


def test_preview_when_set_again_then_the_old_one_and_its_row_are_gone(fly):
    app, view, bar = preview(fly, "text")
    new = fly.ttext.TText(EditableFont(), app.preview_box, mode="text")
    app.set_preview(new)
    assert view.closed and bar.closed and not new.closed
    assert [child for child in app.children if child in (view, bar)] == []
    assert app.bar.view is new


def test_masters_when_unknown_name_then_refused_without_error(fly):
    control = fly.keep(fly.fly_page.MasterInput(None))
    control.set_masters(["Thin", "Bold"], "Thin")
    assert not control.set_current("Black") and control.current() == "Thin"
    assert control.set_current("Bold") and control.current() == "Bold"


def test_preview_when_a_plain_tab_does_not_use_it_then_hidden_only_there(fly):
    app = tool(fly, "Glyphs", preview="tglyph")
    lifecycle = importlib.import_module("fontlabapp.fontui.lifecycle")
    plain = app.add_tab(NS(title="Text", build=lambda shell: lifecycle.Owned(shell.widget)))
    plain.uses_preview = False
    app.tabs.setCurrentIndex(1)
    assert app.preview_box.isHidden()
    app.tabs.setCurrentIndex(0)
    assert not app.preview_box.isHidden()


def test_escape_when_any_tab_has_edits_then_the_window_stays_until_close(fly):
    app = tool(fly, "One", "Two")
    app.escape_closes = True
    edits = [1]
    app.set_actions(app.made[1], dirty=lambda: bool(edits))
    assert app.window_key(QtCore.Qt.Key_Escape)
    assert not app.closed and "Apply or revert your edits" in app.status.text()
    edits.clear()
    assert app.window_key(QtCore.Qt.Key_Escape) and app.closed


def test_escape_when_the_font_of_the_edits_is_gone_then_closes(fly):
    app = tool(fly, "One")
    app.escape_closes = True
    app.set_actions(app.made[0], dirty=lambda: 1 / 0)
    assert app.window_key(QtCore.Qt.Key_Escape) and app.closed


def test_widget_when_build_fails_then_what_it_made_is_closed(fly):
    made = []

    class Broken(fly.fly.FlyWidget):
        def build(self):
            made.append(self)
            self.add_page("Half")
            raise ValueError("no masters")

    with pytest.raises(ValueError, match="no masters"):
        Broken("Broken", package=lambda: PACKAGE)
    assert made[0].closed


def test_close_when_it_fails_with_a_sentence_then_one_period(fly):
    app = tool(fly, "One")

    def refuse():
        raise RuntimeError("Still writing.")

    app.on_close = refuse
    app._run_action("close")
    assert app.status.text() == "Close incomplete: Still writing. Retry Close."


def test_all_masters_when_chosen_again_then_the_lines_do_not_multiply(fly):
    view = fly.keep(fly.ttext.TText(EditableFont(), mode="text"))
    bar = fly.keep(fly.ttext_bar.TTextBar(view))
    view.set_lines([fly.ttext_model.Line("A"), fly.ttext_model.Line("V")])
    bar.masters.setCurrentIndex(bar.masters.findText(fly.ttext_bar.EACH))
    count = len(view.lines_model.lines)
    for _ in range(3):
        bar._chosen()
    assert count == len(view.lines_model.lines) == 2 * len(bar._known())
    bar.masters.setCurrentIndex(0)
    assert [line.text for line in view.lines_model.lines] == ["A", "V"]


def test_child_when_its_callback_fails_then_the_bar_says_so(fly):
    app = tool(fly, "One")

    def fail(*args):
        raise TypeError("bad glyph")

    glyphs = app.made[0].add_glyphs(on_change=fail)
    glyphs.field.setText("A")
    assert app.status.text() == "Error: bad glyph"


def test_hosted_fly_when_escape_then_the_dialog_closes_unless_edits_wait(fly):
    from PySide6 import QtTest, QtWidgets

    hosting = importlib.import_module("fontlabapp.fontui.hosting")

    class Dialog(QtWidgets.QDialog):
        def closeEvent(self, event):
            self.fly.close()

    dialog = Dialog()
    dialog.fly = hosting.host_fly(dialog, "Hosted")
    page, edits = dialog.fly.add_page("One"), [1]
    dialog.fly.set_actions(page, dirty=lambda: bool(edits))
    dialog.show()
    QtTest.QTest.keyClick(dialog, QtCore.Qt.Key_Escape)
    assert dialog.isVisible() and not dialog.fly.closed
    edits.clear()
    QtTest.QTest.keyClick(dialog, QtCore.Qt.Key_Escape)
    assert dialog.fly.closed and not dialog.isVisible()


def test_preview_when_the_old_font_is_closed_then_refresh_shows_the_new_one(fly, monkeypatch):
    fonts = [EditableFont(), EditableFont()]
    current = [fonts[0]]
    monkeypatch.setattr(fly.fly.FlyWidget, "font", property(lambda self: current[0]))
    monkeypatch.setattr(fly.fly, "_same_font", lambda one, other: one is other)
    app = tool(fly, "One", preview="text")
    app.set_actions(app.made[0], refresh=lambda: None)
    app.preview.set_text("A")

    def closed():
        raise RuntimeError("Font document has been closed")

    app.preview.lines_model._reads[None].reset = closed
    current[0] = fonts[1]
    app.refresh_button.click()
    assert app.preview.font is fonts[1] and "closed" not in app.status.text()


def test_main_button_when_apply_becomes_it_again_then_apply_is_last(fly):
    app = tool(fly, "One")
    export = fly.fly.QtGui.QPushButton("Export", app.widget)
    app.set_actions(app.made[0], apply=lambda: None, more=[export], primary=export)
    app.set_actions(app.made[0], apply=lambda: None, more=[export], primary="apply")
    assert app._last_in_bar() is app.apply_button or app._last_in_bar() == app.apply_button
