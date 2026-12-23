# this_file: tests/test_background_dialog.py
"""Real compact panel class and shared owned signal/close machinery."""

import sys
from types import SimpleNamespace as NS

import fontlabapp.masters.background.ui as ui
import fontlabapp.masters.background.native as native
import fontlabapp.masters.background.model as api
import pytest
from fontlabapp.core import scripting


class Signal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def disconnect(self, slot):
        self.slots.remove(slot)

    def emit(self, *args):
        for slot in tuple(self.slots):
            slot(*args)


class Widget:
    def __init__(self, *args):
        self.text = args[0] if args and isinstance(args[0], str) else ""
        self.clicked = Signal()
        self.finished = Signal()
        self.destroyed = Signal()
        self.children = []
        self.closed = False
        self.deleted = False

    def setWindowTitle(self, title):
        self.title = title

    def setFixedSize(self, w, h):
        self.size = (w, h)

    def addWidget(self, child):
        self.children.append(child)

    def setDefault(self, value):
        self.default = value

    def setWordWrap(self, value):
        self.wrap = value

    def setText(self, text):
        self.text = text

    def close(self):
        self.closeEvent(NS())
        return True

    def closeEvent(self, event):
        self.closed = True

    def deleteLater(self):
        self.deleted = True

    def show(self):
        pass

    def raise_(self):
        pass

    def windowFlags(self):
        return 0

    def setWindowFlags(self, flags):
        self.flags = flags


@pytest.fixture
def owned(monkeypatch):
    gui = NS(
        QDialog=Widget,
        QVBoxLayout=Widget,
        QLabel=Widget,
        QLineEdit=Widget,
        QPushButton=Widget,
    )
    lookup = lambda name: (
        NS(QtGui=gui, QtCore=NS(Qt=NS(WindowStaysOnTopHint=1)))
        if name == "PythonQt"
        else NS(MainWindow=lambda: None)
    )
    monkeypatch.setattr(ui, "_native", lookup)
    monkeypatch.setattr(scripting, "_native", lookup)
    monkeypatch.setattr(sys, "_fontlab_samples", {}, raising=False)
    return gui


@pytest.mark.parametrize("mode", ["scale", "shift"])
def test_panel_reads_current_numeric_field_and_successfully_closes(
    owned, monkeypatch, mode
):
    calls = []
    monkeypatch.setattr(
        api, "run", lambda mode, value, *, confirm: calls.append((mode, value)) or {"changed": 3}
    )
    dialog = ui.show_dialog(mode)
    assert not dialog.closed and dialog.button.default
    dialog.input.text = "12.5"
    dialog.button.clicked.emit(True)
    assert calls == [(mode, "12.5")] and dialog.last_result == {"changed": 3}
    assert dialog.closed and dialog.deleted and not dialog._connections
    assert (
        not dialog.button.clicked.slots
        and not dialog.finished.slots
        and not dialog.destroyed.slots
    )
    assert "background-" + mode not in sys._fontlab_samples


def test_invalid_input_is_actionable_without_closing_or_clearing_the_field(
    owned, monkeypatch
):
    def run(mode, value, *, confirm):
        api.numeric(value)

    monkeypatch.setattr(api, "run", run)
    dialog = ui.show_dialog("scale")
    dialog.input.text = "invalid"
    dialog.button.clicked.emit(True)
    assert (
        not dialog.closed
        and dialog.input.text == "invalid"
        and "finite number" in dialog.status.text
    )
    dialog.close()
    assert dialog.deleted


def test_manual_close_never_invokes_the_writer_and_reopen_replaces_only_owned_panel(
    owned, monkeypatch
):
    monkeypatch.setattr(api, "run", lambda *args: pytest.fail("Cancel must not write"))
    first = ui.show_dialog("shift")
    second = ui.show_dialog("shift")
    assert first.deleted and not second.closed
    second.close()
    assert second.deleted


def test_public_modes_delegate_and_validate_before_capture(monkeypatch):
    calls = []

    class Backend:
        def __init__(self):
            calls.append("init")

        def capture(self, mode):
            calls.append(("capture", mode))
            return mode

        def apply(self, source, operation):
            calls.append(("apply", source, operation))
            return {"changed": 1}

    monkeypatch.setattr(native, "Backend", Backend)
    with pytest.raises(ValueError):
        api.run("scale", "bad")
    assert not calls
    assert api.run("shift", "-1.5") == {"changed": 1}
    assert calls[-1][2] == api.Transform("shift", -1.5)
    assert api.show("replace") == {"changed": 1} and calls[-1][2] is None
    monkeypatch.setattr(ui, "show_dialog", lambda mode: ("owned", mode))
    assert api.show("scale") == ("owned", "scale") and api.show("shift") == (
        "owned",
        "shift",
    )
    with pytest.raises(ValueError):
        api.show("other")


def test_skip_summary_is_bounded_and_immediate_replace_reports_it(monkeypatch):
    entries = tuple(f"{name} (Bold) — locked" for name in "abcdef")
    assert api.skip_status(()) == {}
    status = api.skip_status(entries)
    assert status["skipped_count"] == 6 and status["skipped"] == entries
    note = status["skip_note"]
    assert note.startswith("Skipped 6: a (Bold) — locked") and "f (Bold)" not in note
    messages = []
    window = NS(statusBar=lambda: NS(showMessage=messages.append))
    monkeypatch.setattr(api, "_native", lambda name: NS(MainWindow=lambda: window))
    monkeypatch.setattr(api, "run", lambda mode: {"changed": 0, **status})
    assert api.show("replace")["changed"] == 0
    assert note in messages[0]


def test_numeric_mixed_batch_previews_before_apply(owned, monkeypatch):
    skipped = ("a (Regular) — locked", "b (Bold) — automatic")
    writes = []
    source = NS(skipped=skipped, targets=(object(),), fingerprint=("selection",))
    backend = NS(capture=lambda mode: source, apply=lambda *args: writes.append(args) or {"changed": 1})
    monkeypatch.setattr(native, "Backend", lambda: backend)
    dialog = ui.show_dialog("shift")
    dialog.input.text = "20"
    dialog.button.clicked.emit(True)
    assert not writes and not dialog.closed
    assert "Skipped 2" in dialog.status.text and "a (Regular)" in dialog.status.text
    dialog.button.clicked.emit(True)
    assert len(writes) == 1 and dialog.closed


def test_numeric_skip_preview_never_applies_changed_selection(owned, monkeypatch):
    source = NS(skipped=("a (Bold) — locked",), targets=(object(),), fingerprint=("a",))
    backend = NS(capture=lambda mode: source, apply=lambda *args: pytest.fail("stale confirmation"))
    monkeypatch.setattr(native, "Backend", lambda: backend)
    dialog = ui.show_dialog("scale")
    dialog.input.text = "50"
    dialog.button.clicked.emit(True)
    source.skipped, source.fingerprint = (), ("b",)
    dialog.button.clicked.emit(True)
    assert not dialog.closed and "changed" in dialog.status.text
    dialog.close()
