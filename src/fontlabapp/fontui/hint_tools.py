# this_file: src/fontlabapp/fontui/hint_tools.py
# SPDX-License-Identifier: Apache-2.0
"""Two hint tasks in the shared shell with a read-only glyph canvas."""

from types import SimpleNamespace
from typing import Any

from PythonQt import QtGui

import fontlabapp.fontui as fontui
from fontlabapp.core import scripting
from fontlabapp.fontui.appshell import AppShell
from fontlabapp.fontui.lifecycle import Owned

from fontlabapp.masters.layers.writer import plural
from fontlabapp.qt.help import set_help
from fontlabapp.qt.properties import value
from fontlabapp.qt.widgets import _cleanup_failure
from fontlabapp.hints.postscript import hint_counts

from fontlabapp.studios.hint_tools.session import Session


class HintTab(Owned):
    """Explicit hint direction/scope controls and a sortable captured-target table."""

    def __init__(self, shell: Any, session: Session, mode: str) -> None:
        super().__init__(shell.widget)
        self.shell, self.session, self.mode = shell, session, mode
        self.all_masters = QtGui.QCheckBox("All masters", self.widget)
        self.bases = QtGui.QCheckBox("Edit composite bases", self.widget)
        self.horizontal = QtGui.QCheckBox("Horizontal hints", self.widget)
        self.vertical = QtGui.QCheckBox("Vertical hints", self.widget)
        scope = QtGui.QHBoxLayout()
        self.layout.addLayout(scope)
        scope.addWidget(self.all_masters)
        scope.addWidget(self.bases)
        set_help(
            self.all_masters,
            "All masters",
            "Changes the selected glyphs in every master. Leave off for the master "
            "active when you opened Hint Tools. Locked and automatic layers are skipped.",
        )
        set_help(
            self.bases,
            "Edit composite bases",
            "Also changes hints in bases of automatic composites. FontLab may rebuild "
            "these composites and lose anchors or locks that Undo cannot restore.",
        )
        directions = QtGui.QHBoxLayout()
        self.layout.addLayout(directions)
        for control, direction in (
            (self.horizontal, "Horizontal"),
            (self.vertical, "Vertical"),
        ):
            directions.addWidget(control)
            set_help(
                control,
                f"{direction} hints",
                f"Removes {direction.lower()} PostScript hints from the selected glyphs "
                "in the chosen masters. TrueType instructions stay unchanged.",
            )
        self.horizontal.setChecked(True)
        self.vertical.setChecked(True)
        self.horizontal.setVisible(mode == "remove")
        self.vertical.setVisible(mode == "remove")
        help_text = (
            "Set alignment zones and standard stems in Font Info first. "
            "Autohint can change font hint settings and node links."
            if mode == "autohint"
            else "Only the ticked PostScript hints are removed. TrueType instructions stay unchanged."
        )
        label = QtGui.QLabel(help_text, self.widget)
        label.setWordWrap(True)
        self.layout.addWidget(label)
        discard = QtGui.QPushButton("Discard preview", self.widget)
        scope.addStretch(1)
        scope.addWidget(discard)
        set_help(
            discard,
            "Discard preview",
            "Clears the hint counts on this tab so you can refresh the selection. "
            "Changes already applied stay in the font.",
        )
        self.connect(discard.clicked, lambda *args: self.discard())
        for option in (self.all_masters, self.bases, self.horizontal, self.vertical):
            self.connect(option.toggled, lambda *args: self.discard())
        self.rows = []
        self.table = fontui.glyph_table(
            ["Glyph", "Master", "H", "V", "New H", "New V", "Result"],
            self.widget,
        )
        self.layout.addWidget(shell.embed(self.table), 1)
        set_help(
            self.table.view,
            "PostScript hints",
            "Select a row to see its glyph and master. Preview counts horizontal (H) and "
            "vertical (V) hints and lists skipped layers. New H and New V show the "
            "actual counts after applying.",
        )
        set_help(
            self.table.filter_box,
            "Filter",
            "Shows only rows containing this text. Hidden layers are still included "
            "when you apply the changes.",
        )
        self.connect(self.table.row_selected, self.row_selected)
        self.list_selection()
        shell.set_actions(
            self,
            refresh=self.refresh,
            preview=self.preview,
            apply=self.apply,
            dirty=lambda: self.session.accepted is not None,
            ready=lambda: self.session.accepted is not None,
            apply_label="Autohint" if mode == "autohint" else "Remove hints",
        )

    def list_selection(self) -> None:
        """Show the selection without accepting any changes on the user's behalf."""
        master = self.session.master
        self.table.set_rows(
            [
                (name, master, (master, "", "", "", "", ""))
                for name in self.session.names
            ]
        )
        self.shell.set_status(
            "Preview to check the selected layers."
            if self.session.names
            else "Select glyphs in the Font window and press Refresh."
        )

    def options(self) -> tuple:
        return (
            self.mode,
            bool(self.all_masters.isChecked()),
            bool(self.bases.isChecked()),
            bool(self.horizontal.isChecked()),
            bool(self.vertical.isChecked()),
        )

    def discard(self) -> None:
        self.session.accepted = None
        self.rows = self.session.rows = []
        self.list_selection()

    def refresh(self) -> None:
        self.session.refresh()
        self.list_selection()
        self.bases.setChecked(False)

    def preview(self) -> list:
        rows = self.rows = self.session.preview(*self.options())
        self.table.set_rows(
            [
                (
                    str(r.glyph.name),
                    r.master,
                    (r.master, *r.before, "", "", r.note or "Ready"),
                )
                for r in rows
            ]
        )
        self.shell.set_status(
            f"Checked {plural(len(rows), 'layer')}. The font is unchanged."
        )
        if rows:
            self.row_selected(str(rows[0].glyph.name), rows[0].master)
        return rows

    def apply(self) -> dict:
        result = self.session.apply(*self.options())
        self.table.set_rows(
            [
                (
                    str(r.glyph.name),
                    r.master,
                    (
                        r.master,
                        *r.before,
                        *(hint_counts(r.layer) if not r.note else ("", "")),
                        r.note or "Applied",
                    ),
                )
                for r in self.rows
            ]
        )
        self.shell.set_status(
            f"Changed {plural(result['layers'], 'layer')}. "
            + "; ".join(result.get("mismatches", ()))
            + " "
            + result.get("pending_note", "")
        )
        if self.shell.preview is not None:
            self.shell.preview.refresh()
        return result

    def row_selected(self, name: str, layer: str | None = None) -> None:
        try:
            self.session.package()
            if self.shell.preview is not None:
                self.shell.preview.load(name, layer)
        except (ValueError, RuntimeError) as error:
            self.shell.set_status(str(error))


def show(
    parent: Any = None,
    *,
    package: Any = None,
    selection: Any = None,
    font: Any = None,
    preview: Any = None,
) -> AppShell:
    """Open Hint Tools, capturing one font and independent plans for both tabs."""
    provider = package or scripting.current_package
    empty = fontui._no_font_window("Hint Tools", provider, parent)
    if empty is not None:
        return empty
    shell = AppShell("Hint Tools", "tglyph", parent=parent, package=provider)
    try:
        for title, mode in (
            ("Autohint", "autohint"),
            ("Remove hints", "remove"),
        ):
            session = Session(provider, selection or scripting.names_selected_names)
            shell.add_tab(
                SimpleNamespace(
                    title=title,
                    build=lambda app, s=session, m=mode: fontui._construct(
                        HintTab, app, s, m
                    ),
                )
            )
        canvas = (
            preview(shell)
            if preview
            else fontui.glyph_view(
                (font or fontui.current_font)(),
                shell.widget,
                layer=session.master,
                controls=False,
                read_only=True,
                label_prefix="Hint Tools",
                hint_check=shell.hint_check,
            )
        )
        shell.set_preview(canvas)
        shell.set_about(
            "Source: https://github.com/fontlabcom/fontlab-python-scriptmix\n"
            "Credits: FontLab sample authors and App contributors. Apache-2.0."
        )
        shell.preview_button.setText("Preview")
        set_help(
            shell.preview_button,
            "Preview",
            "Counts the existing PostScript hints and lists the layers that would change. "
            "No hints are added or removed yet.",
        )

        def apply_help(index: int) -> None:
            if index == 0:
                set_help(
                    shell.apply_button,
                    "Autohint",
                    "Adds PostScript hints to the listed layers with outlines in one "
                    "Undo step. FontLab may also change font hint settings and node links.",
                )
            elif index == 1:
                set_help(
                    shell.apply_button,
                    "Remove hints",
                    "Removes the ticked PostScript hint directions from the listed "
                    "layers in one Undo step. Guidelines and TrueType instructions stay unchanged.",
                )

        shell.connect(shell.tabs.currentChanged, apply_help)
        apply_help(0)
        shell.show()
        # Leave room for the counts beside a small, resizable glyph preview.
        shell.widget.resize(
            min(640, value(shell.widget, "width")), value(shell.widget, "height")
        )
        shell.splitter.setSizes([440, 180])
    except BaseException as error:
        _cleanup_failure(shell, error)
        raise
    return shell
