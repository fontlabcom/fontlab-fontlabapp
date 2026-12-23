# this_file: tests/test_fontui_fly.py
"""FlyWidget, its two windows, the page areas, the shared inputs and the TText row (real Qt)."""

import types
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
    app._pages[app.made[0].widget] = types.SimpleNamespace(areas={}, show_extras=print)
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
