# this_file: tests/test_master_point_counts_dialog.py
"""Actual Qt controls for the complete plain report window and owned terminals."""

import os
import sys
from types import SimpleNamespace as NS

import pytest

if os.environ.get("FONTLABAPP_TEST_QT5") == "1":
    from PyQt5 import QtCore as C, QtGui as G, QtWidgets as W
else:
    from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
import fontlabapp.masters.point_counts.ui as ui
import fontlabapp.masters.point_counts.model as model
import fontlabapp.masters.point_counts.native as api
from fontlabapp.core import scripting
from fontlabapp.contours.point_counts.model import Counts, LayerCount
from fontlabapp.qt.help import missing_help


class Gui:
    QCloseEvent = G.QCloseEvent

    def __getattr__(self, name):
        return getattr(W, name)


QT = NS(QtCore=C, QtGui=Gui())


@pytest.fixture
def widget(monkeypatch):
    app = W.QApplication.instance() or W.QApplication([])
    monkeypatch.setattr(
        scripting,
        "_native",
        lambda n: QT if n == "PythonQt" else NS(MainWindow=lambda: None),
    )
    monkeypatch.setattr(ui, "_native", lambda n: QT)
    monkeypatch.setattr(sys.modules["fontlabapp"], "_native", lambda n: QT)
    monkeypatch.setattr(
        api, "capture", lambda: (LayerCount("Bold", Counts(1, 1, 2, 1)),)
    )
    monkeypatch.setattr(sys, "_fontlab_samples", {}, raising=False)
    dialog = model.show()
    yield dialog, app
    if not dialog._closed:
        dialog.close()
    C.QCoreApplication.sendPostedEvents(None, C.QEvent.DeferredDelete)


def test_master_point_counts_help_explains_the_selection(widget):
    dialog, _ = widget
    assert missing_help(dialog) == []
    assert "master layer" in dialog.output.statusTip()


def test_resizable_window_and_readonly_full_text(widget):
    dialog, app = widget
    app.processEvents()
    assert dialog.windowTitle() == "Master Point Counts" and not dialog.isModal()
    assert (dialog.width(), dialog.height()) == (400, 300)
    assert dialog.minimumSize() != dialog.maximumSize()
    assert dialog.windowFlags() & C.Qt.WindowType_Mask == C.Qt.Window
    assert dialog.windowFlags() & C.Qt.WindowStaysOnTopHint, (
        "Menu launcher preserves report chrome and adds TypeRig priority"
    )
    assert dialog.output.isReadOnly()
    assert (
        dialog.output.toPlainText()
        == "Layer: Bold\nTotal: 4 Points - 2 Handles, 2 Nodes, 1 Paths\n"
    )
    rect = dialog.output.geometry()
    assert (rect.x(), rect.y(), rect.width(), rect.height()) == (6, 6, 388, 288)
    dialog.output.selectAll()
    assert dialog.output.textCursor().hasSelection()


@pytest.mark.parametrize("terminal", ["close", "reject", "escape", "done"])
def test_all_native_terminals_destroy_only_owned_dialog_and_remove_registry(
    widget, terminal
):
    dialog, app = widget
    destroyed = []
    dialog.destroyed.connect(lambda *a: destroyed.append(True))
    if terminal == "escape":
        app.sendEvent(
            dialog, G.QKeyEvent(C.QEvent.KeyPress, C.Qt.Key_Escape, C.Qt.NoModifier)
        )
    elif terminal == "done":
        dialog.done(W.QDialog.Accepted)
    else:
        getattr(dialog, terminal)()
    C.QCoreApplication.sendPostedEvents(None, C.QEvent.DeferredDelete)
    assert destroyed == [True] and model.KEY not in sys._fontlab_samples
    assert dialog._completion_lifetime.closed and not dialog._completion_lifetime.hooks


def test_repeated_public_launch_closes_previous_snapshot(widget):
    first, _app = widget
    destroyed = []
    first.destroyed.connect(lambda *a: destroyed.append(True))
    second = model.show()
    assert second is not first and sys._fontlab_samples[model.KEY] is second
    second.close()
    C.QCoreApplication.sendPostedEvents(None, C.QEvent.DeferredDelete)
    assert destroyed == [True]


def test_empty_report_still_opens_readonly_window(monkeypatch, widget):
    _old, _app = widget
    monkeypatch.setattr(api, "capture", lambda: ())
    new = model.show()
    assert new.output.toPlainText() == ""
    assert "Select glyphs" in new.output.placeholderText()
    new.close()


def test_capture_failure_prevents_new_window_and_registry(monkeypatch, widget):
    old, _app = widget
    old.close()

    def fail():
        raise ValueError("owned failure")

    monkeypatch.setattr(api, "capture", fail)
    with pytest.raises(ValueError, match="owned failure"):
        model.show()
    assert model.KEY not in sys._fontlab_samples


def test_parent_destruction_clears_owned_completion_registry(widget):
    old, _app = widget
    old.close()
    parent = W.QWidget()
    panel = ui.dialog_type(QT)(parent)
    sys._fontlab_samples[model.KEY] = panel
    parent.deleteLater()
    C.QCoreApplication.sendPostedEvents(None, C.QEvent.DeferredDelete)
    assert model.KEY not in sys._fontlab_samples and panel._completion_lifetime.closed


def test_late_rejection_after_owned_close_is_inert(widget):
    panel, _app = widget
    panel.close()
    panel.reject()
    assert panel._closed


def test_constructor_control_failure_releases_completion_before_deletion(
    monkeypatch, widget
):
    old, _app = widget
    old.close()
    created = []
    destroyed = []

    class Dialog(W.QDialog):
        def __init__(self, parent=None):
            super().__init__(parent)
            created.append(self)
            self.destroyed.connect(lambda *a: destroyed.append(True))

    def fail(*args):
        raise RuntimeError("owned constructor fault")

    gui = Gui()
    gui.QDialog = Dialog
    gui.QVBoxLayout = fail
    with pytest.raises(RuntimeError, match="owned constructor fault"):
        ui.dialog_type(NS(QtCore=C, QtGui=gui))()
    C.QCoreApplication.sendPostedEvents(None, C.QEvent.DeferredDelete)
    assert destroyed == [True] and created[0]._completion_lifetime.closed
