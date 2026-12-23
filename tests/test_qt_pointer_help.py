# this_file: tests/test_qt_pointer_help.py
"""FontLab reads the status tip of the widget under the pointer."""

import pytest
from _studio_qt import studio_qt  # noqa: F401

from fontlabapp.qt.help import missing_help, set_help
from fontlabapp.qt.polish import polish

pytestmark = pytest.mark.usefixtures("studio_qt")


@pytest.mark.parametrize(
    "kind",
    [
        "QSpinBox",
        "QDoubleSpinBox",
        "QComboBox",
        "QTableWidget",
        "QTreeWidget",
        "QListWidget",
        "QPlainTextEdit",
        "QTextEdit",
    ],
)
def test_pointer_target_when_help_removed_then_audit_names_owner(kind):
    from PythonQt import QtGui

    window = QtGui.QWidget()
    field = getattr(QtGui, kind)(window)
    QtGui.QVBoxLayout(window).addWidget(field)
    if kind == "QComboBox":
        field.setEditable(True)
    set_help(field, "Glyphs", "Shows the selected glyphs. Click to edit.")
    target = (
        field.viewport() if field.inherits("QAbstractScrollArea") else field.lineEdit()
    )
    window.show()
    hit = window.childAt(target.mapTo(window, target.rect().center()))
    window.close()
    assert hit == target
    assert target.statusTip() == field.statusTip()
    assert target.toolTip() == "Shows the selected glyphs."
    assert missing_help(window) == []
    target.setStatusTip("")
    role = "viewport" if field.inherits("QAbstractScrollArea") else "editor"
    assert missing_help(window) == [f"{kind} Glyphs ({role})"]


def test_table_when_header_viewport_has_no_help_then_named():
    from PythonQt import QtGui

    window = QtGui.QWidget()
    table = QtGui.QTableView(window)
    set_help(table, "Pairs", "Lists all kerning pairs.")
    header = table.horizontalHeader()
    assert header.viewport().statusTip() == table.statusTip()
    header.viewport().setStatusTip("")
    assert missing_help(window) == ["QTableView Pairs (column header viewport)"]


def test_combo_when_editable_after_help_then_polish_supplies_editor_help():
    from PythonQt import QtGui

    window = QtGui.QWidget()
    box = QtGui.QComboBox(window)
    set_help(box, "Master", "Select the master to edit.")
    box.setEditable(True)
    assert missing_help(window) == ["QComboBox Master (editor)"]
    polish(window)
    assert box.lineEdit().statusTip() == box.statusTip()
    assert box.lineEdit().toolTip() == box.toolTip()
    assert missing_help(window) == []


def test_audit_when_field_labels_or_checkable_group_lack_help_then_named():
    from PythonQt import QtGui

    window = QtGui.QWidget()
    row = QtGui.QHBoxLayout(window)
    label, field = QtGui.QLabel("Left"), QtGui.QSpinBox()
    row.addWidget(label)
    row.addWidget(field)
    set_help(field, "Left sidebearing", "Space at the left of the glyph.")
    label.setStatusTip("")
    box = QtGui.QGroupBox("Options", window)
    box.setCheckable(True)
    QtGui.QGroupBox("Decoration", window)
    QtGui.QLabel("Status", window)
    assert missing_help(window) == ["QLabel Left", "QGroupBox Options"]
    set_help(box, "Options", "Enable the settings below.")
    set_help(field, "Left sidebearing", "Space at the left of the glyph.")
    assert missing_help(window) == []


def test_audit_when_root_is_combo_then_one_editor_warning_uses_field_name():
    from PythonQt import QtGui

    box = QtGui.QComboBox()
    box.setEditable(True)
    box.setAccessibleName("Reference glyph")
    box.lineEdit().setText("A")
    assert missing_help(box) == ["QComboBox Reference glyph"]
    set_help(box, "Reference glyph", "Choose the reference for the sidebearings.")
    box.lineEdit().setStatusTip("")
    assert missing_help(box) == ["QComboBox Reference glyph (editor)"]


def test_audit_when_detached_explicit_label_loses_help_then_named():
    from PythonQt import QtGui

    window = QtGui.QWidget()
    label = QtGui.QLabel("Width", window)
    field = QtGui.QLineEdit(window)
    field.setPlaceholderText("New advance width")
    assert missing_help(window) == ["QLineEdit New advance width"]
    set_help(field, "Width", "Set a new width in font units.", label=label)
    label.setStatusTip("")
    assert missing_help(window) == ["QLabel Width"]


def test_combo_when_editor_rebuilt_then_reapplying_help_restores_pointer_target():
    from PythonQt import QtGui

    box = QtGui.QComboBox()
    box.setEditable(True)
    set_help(box, "Master", "Select the master to edit.")
    box.setEditable(False)
    box.setEditable(True)
    assert missing_help(box) == ["QComboBox Master (editor)"]
    set_help(box, "Master", "Select the master to edit.")
    assert box.lineEdit().statusTip() == box.statusTip()
    assert box.lineEdit().toolTip() == box.toolTip()
    assert missing_help(box) == []
