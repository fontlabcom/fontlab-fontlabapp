# this_file: tests/test_qt_help_polish.py
"""F1 help and the panel look of windows, checked against real Qt widgets (issue 280)."""

from types import SimpleNamespace

import pytest
from _studio_qt import studio_qt  # noqa: F401 - fixture

from fontlabapp.qt import compact, help, polish


@pytest.fixture
def gui(studio_qt, monkeypatch):  # noqa: F811
    from PythonQt import QtCore, QtGui

    monkeypatch.setattr(
        compact, "_qt", lambda: SimpleNamespace(QtGui=QtGui, QtCore=QtCore)
    )
    monkeypatch.setattr(polish, "_qt", compact._qt)
    return QtGui


# Help ---------------------------------------------------------------------------------
def test_set_help_when_field_follows_label_then_both_get_title_and_first_sentence(gui):
    window = gui.QWidget()
    row = gui.QHBoxLayout(window)
    label, field = gui.QLabel("LSB"), gui.QLineEdit()
    row.addWidget(label)
    row.addWidget(field)
    help.set_help(field, "Left sidebearing", "Space at the left. Type units.")
    for widget in (field, label):
        assert widget.statusTip() == (
            "**Left sidebearing**\n\nSpace at the left. Type units."
        )
        assert widget.toolTip() == "Space at the left."


def test_set_help_when_grid_row_then_its_label_and_not_the_row_above(gui):
    window = gui.QWidget()
    grid = gui.QGridLayout(window)
    labels = [gui.QLabel("One"), gui.QLabel("Two")]
    fields = [gui.QLineEdit(), gui.QLineEdit()]
    for index in range(2):
        grid.addWidget(labels[index], index, 0)
        grid.addWidget(fields[index], index, 1)
    help.set_help(fields[1], "Second", "The value of the second row.")
    assert labels[0].statusTip() == "" and labels[1].statusTip()


def test_set_help_when_button_after_label_then_label_keeps_its_own_help(gui):
    window = gui.QWidget()
    row = gui.QHBoxLayout(window)
    label, button = gui.QLabel("units"), gui.QPushButton("Go")
    row.addWidget(label)
    row.addWidget(button)
    help.set_help(button, "Go", "Starts the calculation.")
    assert label.statusTip() == "" and button.statusTip()


def test_set_help_when_action_then_accepted(gui):
    action = gui.QAction("Copy", None)
    assert help.set_help(action, "Copy", "Copies the table as text.") is action
    assert action.statusTip().startswith("**Copy**")


@pytest.mark.parametrize(
    ("title", "text"),
    [
        ("", "Text."),
        ("Title", " "),
        ("Title", "a | b"),
        ("Title", "@key"),
        ("@key", "Text."),
        ("Round", "Round."),
        ("Round", "**round**"),
    ],
)
def test_set_help_when_fontlab_would_cut_it_or_it_says_nothing_then_refused(
    gui, title, text
):
    button = gui.QPushButton("Round")
    with pytest.raises(ValueError):
        help.set_help(button, title, text)
    assert button.statusTip() == ""


def test_escape_help_when_user_data_has_markup_then_accepted_and_literal_in_tooltip(
    gui,
):
    button = gui.QPushButton("Go")
    help.set_help(button, "Go", f"Uses {help.escape_help('@MMK_L*|<b>')} now.")
    assert "|" not in button.statusTip() and "<b>" not in button.statusTip()
    assert "@MMK_L*|" in button.toolTip()


def test_set_help_when_widget_refuses_then_window_can_still_open():
    broken = SimpleNamespace()
    assert help.set_help(broken, "Go", "Starts it.") is broken


def test_missing_help_when_some_controls_lack_it_then_named(gui):
    window = gui.QWidget()
    layout = gui.QVBoxLayout(window)
    named, bare, table = gui.QPushButton("A"), gui.QPushButton("B"), gui.QTableWidget()
    for widget in (named, bare, table, gui.QComboBox()):
        layout.addWidget(widget)
    help.set_help(named, "A", "Does the first thing.")
    missing = help.missing_help(window)
    assert len(missing) == 3 and any("B" in name for name in missing)


# Polish -------------------------------------------------------------------------------
def big_window(gui, width=900, height=640):
    window = gui.QWidget()
    window.setWindowTitle("Round & scale")
    layout = gui.QVBoxLayout(window)
    layout.setContentsMargins(20, 20, 20, 20)
    layout.setSpacing(12)
    filler = gui.QTableWidget(2, 2)
    filler.setHorizontalHeaderLabels(["Glyph", "A much longer header text " * 6])
    filler.setMinimumSize(width, height)
    layout.addWidget(filler)
    return window, layout, filler


def test_polish_when_large_then_small_text_once_and_again_for_new_controls(gui):
    window, layout, table = big_window(gui)
    size = window.font().pointSizeF()
    assert polish.polish(window) is window
    small = table.font().pointSizeF()
    assert small == pytest.approx(size * 11 / 13, abs=0.1)
    late = gui.QPushButton("Later")
    layout.addWidget(late)
    polish.polish(window)
    assert table.font().pointSizeF() == small, "text never shrinks twice"
    assert late.font().pointSizeF() == small


def test_polish_when_small_window_then_text_size_kept(gui):
    window, _, table = big_window(gui, 200, 100)
    size = table.font().pointSizeF()
    polish.polish(window)
    assert table.font().pointSizeF() == size


def test_polish_when_heading_repeats_title_then_hidden_and_margins_capped(gui):
    window, layout, _ = big_window(gui, 200, 100)
    heading, note = gui.QLabel("Round & scale"), gui.QLabel("Round & scale")
    font = heading.font()
    font.setPointSizeF(font.pointSizeF() * 1.35)
    heading.setFont(font)
    layout.addWidget(heading)
    layout.addWidget(note)
    polish.polish(window)
    assert heading.isHidden() and not note.isHidden()
    assert layout.contentsMargins().left() == compact.MARGIN
    assert layout.spacing() == compact.SPACING


def test_polish_when_row_has_only_fixed_controls_then_packed_left(gui, studio_qt):  # noqa: F811
    window, layout, _ = big_window(gui, 500, 100)
    row = gui.QHBoxLayout()
    button = gui.QPushButton("Go")
    row.addWidget(gui.QLabel("Step"))
    row.addWidget(gui.QSpinBox())
    row.addWidget(button)
    layout.addLayout(row)
    polish.polish(window)
    polish.polish(window)
    assert row.count() == 4, "one stretch at the end, also after a second call"
    window.show()
    studio_qt.app.processEvents()
    assert button.width() <= button.sizeHint().width() + 2
    assert button.geometry().right() < 300
    window.close()


def test_polish_when_table_then_header_left_capped_with_tooltip_and_tool_widths_kept(
    gui,
):
    window, _, table = big_window(gui)
    table.setColumnWidth(0, 77)
    polish.polish(window)
    assert table.columnWidth(0) == 77, "a width the tool chose is kept"
    assert table.columnWidth(1) == polish.COLUMN_MAX
    model = table.model()
    from PythonQt import QtCore

    tip = model.headerData(1, QtCore.Qt.Horizontal, QtCore.Qt.ToolTipRole)
    assert tip == model.headerData(1, QtCore.Qt.Horizontal)


def test_polish_when_table_explicitly_ascending_then_a_comes_first(gui):
    from PythonQt import QtCore

    window, _, table = big_window(gui)
    table.setItem(0, 0, gui.QTableWidgetItem("B"))
    table.setItem(1, 0, gui.QTableWidgetItem("A"))
    table.setSortingEnabled(True)
    table.sortByColumn(0, QtCore.Qt.AscendingOrder)
    polish.polish(window)
    assert [table.item(row, 0).text() for row in (0, 1)] == ["A", "B"]


def test_polish_when_window_refuses_everything_then_returned_unharmed(gui):
    class Broken:
        def __getattr__(self, name):
            raise RuntimeError(name)

    broken = Broken()
    assert polish.polish(broken) is broken
    polish.focus_first(broken)


def test_panel_footer_when_built_then_secondary_left_main_and_close_right(
    gui, studio_qt
):  # noqa: F811
    window = gui.QWidget()
    root, note = compact.panel_root(window)
    status, again = gui.QLabel("Ready"), gui.QPushButton("Reload")
    apply, close = gui.QPushButton("Apply"), gui.QPushButton("Close")
    root.addLayout(compact.panel_footer(status, (again,), apply, close))
    window.resize(500, 100)
    window.show()
    studio_qt.app.processEvents()
    lefts = [b.geometry().left() for b in (again, apply, close)]
    assert lefts == sorted(lefts) and lefts[1] > 250
    assert root.contentsMargins().left() == compact.MARGIN
    assert root.itemAt(0).widget() is note and note.wordWrap()
    window.close()


def test_polish_when_grid_has_two_gaps_then_preserves_both(gui):
    window = gui.QWidget()
    grid = gui.QGridLayout(window)
    grid.setHorizontalSpacing(6)
    grid.setVerticalSpacing(4)
    polish.polish(window)
    assert (grid.horizontalSpacing(), grid.verticalSpacing()) == (6, 4)


def test_polish_when_step_fails_repeatedly_then_warns_once_by_name(caplog):
    def broken_step():
        raise RuntimeError("no binding")

    for _ in range(2):
        polish._try(broken_step)
    assert [(r.levelname, r.message) for r in caplog.records] == [
        ("WARNING", "polish: broken_step skipped: no binding")
    ]


def test_polish_when_table_explicitly_descending_then_preserves_order(gui):
    from PythonQt import QtCore

    window, _, table = big_window(gui)
    table.setItem(0, 0, gui.QTableWidgetItem("A"))
    table.setItem(1, 0, gui.QTableWidgetItem("B"))
    table.setSortingEnabled(True)
    table.sortByColumn(0, QtCore.Qt.DescendingOrder)
    polish.polish(window)
    assert [table.item(row, 0).text() for row in (0, 1)] == ["B", "A"]


def test_panel_when_fixed_controls_then_field_stays_next_to_label(gui, studio_qt):  # noqa: F811
    window = gui.QWidget()
    root, _ = compact.panel_root(window)
    form = gui.QGridLayout()
    root.addLayout(form)
    label, field = gui.QLabel("Move by"), gui.QDoubleSpinBox()
    field.setMaximumWidth(160)
    form.addWidget(label, 0, 0)
    form.addWidget(field, 0, 1)
    form.addWidget(gui.QCheckBox("Also edit bases of automatic composites"), 1, 1)
    compact._pack_form(form)
    window.resize(600, 150)
    window.show()
    studio_qt.app.processEvents()
    assert field.x() - label.x() <= label.sizeHint().width() + 6
    window.close()


def test_polish_when_layout_deleted_then_other_layouts_still_compacted(gui):
    window = gui.QWidget()
    stale, live = gui.QHBoxLayout(), gui.QGridLayout(window)
    stale.deleteLater()
    from PythonQt import QtCore

    QtCore.QCoreApplication.sendPostedEvents(stale, QtCore.QEvent.DeferredDelete)
    live.setSpacing(12)
    owner = SimpleNamespace(findChildren=lambda kind: [stale, live])
    polish._layouts(owner, gui)
    assert live.spacing() == compact.SPACING


@pytest.mark.parametrize("capped", [False, True])
def test_panel_when_line_edit_then_only_unbounded_fields_stretch(
    gui,
    studio_qt,  # noqa: F811
    capped,
):
    window = gui.QWidget()
    form = gui.QGridLayout(window)
    label, field = gui.QLabel("Value"), gui.QLineEdit()
    if capped:
        field.setMaximumWidth(72)
    form.addWidget(label, 0, 0)
    form.addWidget(field, 0, 1)
    compact._pack_form(form)
    window.resize(650, 100)
    polish.polish(window)
    window.show()
    studio_qt.app.processEvents()
    assert field.x() - label.x() <= label.sizeHint().width() + 6
    assert field.width() <= 72 if capped else field.width() > 500
    window.close()
