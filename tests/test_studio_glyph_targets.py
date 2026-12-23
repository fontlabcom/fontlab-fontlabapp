# this_file: tests/test_studio_glyph_targets.py
"""Glyph list round trips through real Qt controls, including the old 32,767 limit."""

import sys
from importlib import import_module
from types import SimpleNamespace as NS

import pytest
from _studio_qt import isolated_studio_modules, studio_qt  # noqa: F401
from PySide6.QtWidgets import QPushButton

LONG = [f"uni{i:04X}" for i in range(4095)] + ["uniFFFF.alt"]
STUDIOS = {
    "transform_studio": (0, "Transform", "apply"),
    "anchor_studio": (0, "Place anchors", "apply"),
    "interpolation_doctor": (1, "Make Compatible", "make_compatible"),
    "outline_doctor": (0, "Apply Changes", "fix"),
}


@pytest.fixture(params=STUDIOS)
def panel(request, studio_qt, isolated_studio_modules, monkeypatch):  # noqa: F811
    key = request.param
    index, label, writer = STUDIOS[key]
    module = f"fontlabapp.studios.{key}"
    if key == "outline_doctor":
        module = "fontlabapp.fontui.outline_editing"
        monkeypatch.delitem(sys.modules, module, raising=False)
    monkeypatch.setattr("fontlabapp.core.scripting.names_selected_names", lambda: LONG)
    if key == "interpolation_doctor":  # no Glyph window: the Font window selection counts
        audit = import_module("fontlabapp.fontui.master_structure_audit")
        monkeypatch.setattr(audit, "selected_slots", lambda deadline: None)
        monkeypatch.setattr("fontlabapp.core.scripting.names_font_window_selection", lambda **k: LONG)
    glyphs = {
        n: NS(id=i, name=n, layers=[], findLayer=lambda m: None) for i, n in enumerate([*LONG, "uniFFFF"])
    }
    pkg = NS(id=1, master="Regular", masters=["Regular"], findName=glyphs.get)
    shell = import_module(module).show(
        package=lambda: pkg, font=object, preview=lambda *_: None
    )
    studio_qt.owned.append(shell)
    studio = getattr(shell, key)
    tab = studio.views[index].__self__
    buttons = {b.text(): b for b in tab.widget.findChildren(QPushButton)}
    write = buttons.get(label, shell.apply_button)  # Anchor Studio has its own button
    if write is shell.apply_button:
        shell.tabs.setCurrentIndex(index)
        assert write.text() == label
    calls = []
    monkeypatch.setattr(studio, writer, lambda *a, **k: calls.append(a) or True)
    monkeypatch.setattr(studio, "remove_hints", lambda *a, **k: calls.append(a) or 0)
    return NS(
        tab=tab,
        studio=studio,
        shell=shell,
        field=tab.glyphs_field,
        calls=calls,
        select=buttons["Use font selection"],
        write=write,
        # Outline Doctor sends the user to Hint Tools and has no such button.
        hints=write if key == "outline_doctor" else buttons["Remove PostScript hints"],
    )


def test_open_preserves_long_selection_on_every_tab(panel):
    assert panel.studio.native_glyph("uniFFFF").name == "uniFFFF"
    for view in panel.studio.views:
        assert view.__self__.names() == LONG
    if hasattr(panel.tab, "signature"):
        signature = panel.tab.signature()
        # Interpolation Doctor records facts per glyph and master; Outline Doctor the names first.
        found = signature[0] if signature[0] is not True else tuple(fact[0] for fact in signature[-1])
        assert found == tuple(LONG)


def test_selection_button_replaces_edits_with_all_names(panel):
    panel.field.selectAll()
    panel.field.insert("uniFFFF")
    assert panel.tab.names() == ["uniFFFF"]
    panel.select.click()
    assert panel.tab.names() == LONG
    assert panel.field.text() == " ".join(LONG)


def test_selection_that_does_not_round_trip_disables_writes_until_edit(
    panel, monkeypatch
):
    if hasattr(panel.tab, "signature"):
        panel.tab.accepted = panel.tab.signature()
        panel.shell._update_actions()
    assert panel.write.isEnabled()
    panel.studio._selection = lambda: ["uniFFFF.alt"]
    original = panel.field.setText
    monkeypatch.setattr(panel.field, "setText", lambda text: original(text[:7]))
    panel.select.click()
    assert panel.field.text() == "uniFFFF"
    assert not panel.write.isEnabled() and not panel.hints.isEnabled()
    assert "glyph" in panel.shell.status.text().lower()
    panel.write.click()
    panel.hints.click()
    assert not panel.calls
    panel.field.selectAll()
    panel.field.insert("uni0001")
    assert panel.tab.names() == ["uni0001"]
    if not hasattr(panel.tab, "signature"):
        assert panel.write.isEnabled() and panel.hints.isEnabled()


def test_lowered_limit_cannot_retarget_selection(panel):
    panel.field.setMaxLength(32767)
    assert not panel.write.isEnabled() and not panel.hints.isEnabled()
    with pytest.raises(ValueError, match="glyph"):
        panel.tab.names()
    panel.select.click()
    assert panel.tab.names() == LONG


@pytest.mark.parametrize("silent", [True, False])
def test_programmatic_change_does_not_replace_original_names(panel, silent):
    panel.field.blockSignals(silent)
    panel.field.setText("uniFFFF")
    panel.field.blockSignals(False)
    with pytest.raises(ValueError, match="glyph"):
        panel.tab.names()
    assert not panel.write.isEnabled() and not panel.hints.isEnabled()


def test_user_can_clear_glyph_list(panel):
    panel.field.selectAll()
    panel.field.backspace()
    assert panel.tab.names() == []


def test_selection_with_separator_does_not_become_two_glyphs(panel):
    panel.studio._selection = lambda: ["uni0001,uni0002"]
    panel.select.click()
    with pytest.raises(ValueError, match="glyph"):
        panel.tab.names()
    assert not panel.write.isEnabled() and not panel.hints.isEnabled()
