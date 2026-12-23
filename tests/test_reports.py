# this_file: tests/test_reports.py
# SPDX-License-Identifier: Apache-2.0
"""Detached JSON reports import without a host and preserve input snapshots."""

import json
import sys
from types import SimpleNamespace

import pytest
from fontlabapp.qt.help import missing_help


def test_format_report_unicode_plain_text_strict_and_detached():
    from fontlabapp.proof.reports.model import format_report

    data = {"text": "<b>مرحبا</b>", "values": [1]}
    text = format_report(data)
    assert "مرحبا" in text and "\n  " in text
    assert json.loads(text) == data
    with pytest.raises(ValueError):
        format_report({"bad": float("nan")})
    with pytest.raises(TypeError):
        format_report({"bad": object()})


def test_show_report_forwards_immutable_snapshot_and_owned_key(monkeypatch):
    from fontlabapp.proof.reports.model import show_report

    calls = []
    monkeypatch.setitem(
        sys.modules,
        "fontlabapp.proof.reports.ui",
        SimpleNamespace(
            show=lambda text, title, key: calls.append((text, title, key)) or "handle"
        ),
    )
    value = {"rows": [1]}
    assert show_report(value, title="Report", key="test-report") == "handle"
    value["rows"].append(2)
    assert json.loads(calls[0][0]) == {"rows": [1]}
    assert calls[0][1:] == ("Report", "test-report")


@pytest.fixture
def report_ui(monkeypatch):
    import importlib
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtWidgets

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    class Dialog(QtWidgets.QDialog):
        palette = property(QtWidgets.QDialog.palette)

    class Label(QtWidgets.QLabel):
        font = property(QtWidgets.QLabel.font)

    from _studio_qt import gui_namespace

    gui = gui_namespace()
    gui.QDialog, gui.QLabel = Dialog, Label
    parent = Dialog()
    monkeypatch.setitem(
        sys.modules, "PythonQt", SimpleNamespace(QtCore=QtCore, QtGui=gui)
    )
    package = importlib.import_module("fontlabapp")
    monkeypatch.setattr(
        package,
        "_native",
        lambda name: (
            SimpleNamespace(QtCore=QtCore, QtGui=gui)
            if name == "PythonQt"
            else SimpleNamespace(MainWindow=lambda: parent)
        ),
    )
    # Every module that binds Qt at import; monkeypatch restores the old ones.
    for name in [
        n
        for n in sys.modules
        if n.startswith(("fontlabapp.fontui.", "fontlabapp.studios."))
        or n in ("fontlabapp.glyphs.names.ui", "fontlabapp.proof.reports.ui")
    ]:
        monkeypatch.delitem(sys.modules, name, raising=False)
    mod = importlib.import_module("fontlabapp.proof.reports.ui")
    scripting = importlib.import_module("fontlabapp.core.scripting")
    monkeypatch.setattr(scripting, "_native", package._native)
    monkeypatch.setattr(sys, "_fontlab_samples", {}, raising=False)
    yield mod, parent, QtCore
    for dialog in list(sys._fontlab_samples.values()):
        dialog.close()
    from shiboken6 import isValid

    if isValid(parent):
        parent.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    app.processEvents()


def test_report_window_readonly_plain_nonmodal_and_replacement_close(report_ui):
    from fontlabapp.proof.reports.model import show_report

    _mod, _parent, _core = report_ui
    data = {"text": "<b>مرحبا</b>", "rows": [1]}
    first = show_report(data, key="owned-test")
    assert missing_help(first) == []
    assert first.editor.isReadOnly() and not first.isModal()
    assert "<b>مرحبا</b>" in first.editor.toPlainText()
    data["rows"].append(2)
    assert first.report["rows"] == [1]
    assert len(first._connections) == 1  # the parent; the fly owns the buttons
    assert not first.fly.closed and first.fly.connections
    assert len(first._completion_lifetime.hooks) == 2
    assert first._release in first._completion_lifetime.on_destroyed
    second = show_report({"next": True}, key="owned-test")
    assert first._released and first._connections == []
    assert first.fly.closed and first.fly.connections == []
    assert sys._fontlab_samples["owned-test"] is second
    second.close_button.click()
    assert second._released and second._connections == []
    assert "owned-test" not in sys._fontlab_samples
    second._release()


def test_report_parent_destruction_releases_callback_registry(report_ui):
    from fontlabapp.proof.reports.model import show_report

    _mod, parent, core = report_ui
    dialog = show_report({"rows": []}, key="parent-test")
    parent.deleteLater()
    core.QCoreApplication.sendPostedEvents(None, core.QEvent.DeferredDelete)
    assert dialog._released and not dialog._connections
    assert "parent-test" not in sys._fontlab_samples


def test_report_initial_render_failure_disconnects_owned_callbacks(
    report_ui, monkeypatch
):
    mod, _parent, _core = report_ui

    def fail(*args):
        raise RuntimeError("render failed")

    monkeypatch.setattr(mod.QtGui, "QPlainTextEdit", fail)
    with pytest.raises(RuntimeError, match="render failed"):
        mod.show("{}", "Failed", "failed-test")
    assert "failed-test" not in sys._fontlab_samples


def test_reports_import_in_clean_process_without_native_modules():
    import subprocess

    code = """
import importlib.abc, sys
class NoHost(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'fontlab','fontgate','fontpr','PythonQt','PySide6','FL'}:
            raise AssertionError('Eager host import: '+fullname)
sys.meta_path.insert(0, NoHost())
from fontlabapp.proof.reports.model import format_report
assert format_report({'test': 1})
assert 'fontlabapp.proof.reports.ui' not in sys.modules
"""
    import os
    from pathlib import Path

    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))
    subprocess.run([sys.executable, "-c", code], check=True, env=env, timeout=15)


def test_report_show_failure_releases_new_window_without_touching_other_owner(
    report_ui, monkeypatch
):
    mod, parent, _core = report_ui
    created = []

    def failed_show(factory, key):
        dialog = factory(parent)
        created.append(dialog)
        sys._fontlab_samples[key] = dialog
        raise RuntimeError("show failed")

    other = object()
    sys._fontlab_samples["other-owner"] = other
    monkeypatch.setattr(mod, "show_script_dialog", failed_show)
    with pytest.raises(RuntimeError, match="show failed"):
        mod.show("{}", "Failure", "failed-show")
    assert created[0]._released and not created[0]._connections
    assert sys._fontlab_samples == {"other-owner": other}
    sys._fontlab_samples.pop("other-owner")


def test_report_direct_destruction_releases_and_saved_callbacks_are_inert(report_ui):
    from fontlabapp.proof.reports.model import show_report

    _mod, _parent, core = report_ui
    dialog = show_report({"rows": []}, key="direct-delete")
    callbacks = [slot for signal, slot in dialog._connections]
    dialog.deleteLater()
    core.QCoreApplication.sendPostedEvents(None, core.QEvent.DeferredDelete)
    assert dialog._released and not dialog._connections
    assert "direct-delete" not in sys._fontlab_samples
    # The first callback was the Close button. No callback may enter a deleted wrapper.
    for callback in callbacks:
        callback()


@pytest.mark.parametrize(
    "key,report,expected",
    [
        (
            "report_smallcap_consistency",
            {
                "missing_uppercase_smallcaps": ["A"],
                "kerning_mismatches": [
                    {"glyph": "a.sc", "capital": "A", "side": "left"}
                ],
            },
            [
                "A  ·  No small cap for capital",
                "a.sc  ·  Different left kerning class compared with A",
            ],
        ),
        (
            "case_coverage_details",
            {
                "fonts": [
                    {
                        "label": "Test",
                        "master": "Bold",
                        "report": {
                            "rows": [
                                {
                                    "glyph": "a",
                                    "status": "missing",
                                    "direction": "uppercase",
                                },
                                {
                                    "glyph": "b",
                                    "status": "matched",
                                    "counterpart": "B",
                                    "metadata_unknown": True,
                                },
                                {
                                    "glyph": "one",
                                    "status": "uncased",
                                    "metadata_unknown": True,
                                },
                                {
                                    "glyph": "mu",
                                    "status": "excluded_math",
                                    "direction": "uppercase",
                                },
                                {
                                    "glyph": "C",
                                    "status": "export_mismatch",
                                    "counterpart": "c",
                                },
                            ]
                        },
                    }
                ]
            },
            [
                "Test — Bold",
                "a  ·  missing uppercase",
                "b  ·  matched B  ·  unknown category",
                "one  ·  uncased  ·  unknown category",
                "mu  ·  skipped math symbol",
                "C  ·  c is excluded from export",
            ],
        ),
    ],
)
def test_font_audit_details_show_glyphs_and_retain_complete_json(
    report_ui, key, report, expected
):
    from fontlabapp.proof.reports.model import show_report, format_report

    window = show_report(report, key=key)
    assert missing_help(window) == []
    table = window.tables[0]
    assert window.stack.currentWidget() is table.widget
    shown = ["  ·  ".join([row.glyph_name, *row.values]) for row in table.rows]
    if key == "case_coverage_details":
        shown.insert(0, window.sections[0].title)  # one part of the report for each font
    assert shown == expected
    window.full.click()
    assert window.stack.currentWidget() is window.editor
    assert window.editor.toPlainText() == format_report(report)
    window.full.click()
    assert window.stack.currentWidget() is table.widget


def test_report_window_has_one_blue_button_and_the_shared_areas(report_ui):
    from fontlabapp.proof.reports.model import show_report

    window = show_report(
        {"count": 2, "items": [{"glyph": "a", "width": 1}]}, key="areas"
    )
    assert sorted(window.page.areas) == ["inputs", "process"]
    assert [window.parts.item(i).text() for i in range(2)] == ["Summary (1)", "Items (1)"]
    assert window.copy_button.isDefault() and not window.full.isDefault()
    window.parts.setCurrentRow(1)
    assert window.tables[1].columns == ("Glyph", "Width")
    assert window.stack.currentWidget() is window.tables[1].widget
    assert not window.fly.opens_big()
    assert window.fly.preview is None  # nothing says whose glyphs these are


def test_report_preview_follows_the_row_only_for_the_current_font(
    report_ui, monkeypatch
):
    from _tmetrics_fakes import EditableFont

    from fontlabapp.proof.reports.model import show_report

    mod, _parent, _core = report_ui
    monkeypatch.setattr(mod, "current_font", EditableFont)
    data = {"rows": [{"glyph": "A"}, {"glyph": "V"}]}
    assert show_report(data, key="no-preview").fly.preview is None
    window = show_report(data, key="preview", glyphs=True)
    assert [c.name for c in window.fly.preview.cells] == ["A"]
    window.tables[0].select("V")
    assert [c.name for c in window.fly.preview.cells] == ["V"]
    window.full.setChecked(True)
    window.full.setChecked(False)
    assert [c.name for c in window.fly.preview.cells] == ["V"], "still the selected row"
    assert missing_help(window) == []
    # A report about another font keeps its table but shows no glyphs.
    monkeypatch.setattr(mod, "current_package", lambda: SimpleNamespace(id=2))
    other = show_report({**data, "current_id": 1}, key="other", glyphs=True)
    assert other.fly.preview is None and len(other.tables) == 2


def test_report_save_and_copy_give_the_complete_json(report_ui, tmp_path, monkeypatch):
    from fontlabapp.proof.reports.model import format_report, show_report

    mod, _parent, _core = report_ui
    copied = []
    clipboard = SimpleNamespace(setText=copied.append)
    data = {"name": "مرحبا", "rows": [1]}
    window = show_report(data, key="save")
    monkeypatch.setattr(
        mod.QtGui, "QApplication", SimpleNamespace(clipboard=lambda: clipboard)
    )
    window.copy_button.click()
    assert copied.pop() == "Name\tValue\nName\tمرحبا", "the table on show can be pasted as lines"
    window.full.setChecked(True)
    window.copy_button.click()
    assert copied == [format_report(data)]
    window.save(str(tmp_path / "r.json"))
    assert json.loads((tmp_path / "r.json").read_text("utf-8")) == data
    window.save(str(tmp_path / "missing" / "r.json"))
    assert window.status.text().startswith("Not saved:")


def test_report_sections_when_values_nest_then_records_become_tables():
    from fontlabapp.proof.reports.tables import sections

    found = sections(
        {
            "applied": True,
            "empty": [],
            "masters": [
                {"master": "Bold", "rows": [{"glyph_pair": ["A", "V"], "value": -5}]}
            ],
            "codes": ["U+0041"],
        }
    )
    assert [s.title for s in found] == ["Summary", "Masters", "Bold · Rows", "Codes"]
    assert found[0].rows == (("Applied", "yes"), ("Empty", "none"))
    assert found[1].rows == (("Bold", 1),)
    assert found[2].rows == (("A, V", -5),) and found[2].glyphs == (("A", "V"),)
    assert found[3].rows == (("U+0041",),)
    assert sections({})[0].note and sections([])[0].note
    assert sections([[1, 2], [3]])[0].rows == ((1, 2), (3, ""))
