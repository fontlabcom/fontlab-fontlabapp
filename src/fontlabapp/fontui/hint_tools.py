# this_file: src/fontlabapp/fontui/hint_tools.py
# SPDX-License-Identifier: Apache-2.0
"""Two hint tasks in the shared shell with a read-only glyph canvas."""

from types import SimpleNamespace
from typing import Any

from PythonQt import QtGui

import fontlabapp.fontui as fontui
from fontlabapp.core import scripting
from fontlabapp.fontui.appshell import AppShell
from fontlabapp.fontui.fly_page import FlyPage

from fontlabapp.masters.layers.writer import plural
from fontlabapp.qt.help import set_help
from fontlabapp.qt.widgets import _cleanup_failure
from fontlabapp.hints.postscript import hint_counts

from fontlabapp.studios.hint_tools.session import Session


class HintTab(FlyPage):
    """One hint task: the selection and master, the options and the hint counts.

    Left: the selected glyphs and the master. Middle: the options and a
    sortable table of the captured targets. The buttons are in the action bar.
    """

    def __init__(self, shell: Any, session: Session, mode: str) -> None:
        super().__init__(shell.widget, say=lambda text: shell.set_status(text, self))
        self.shell, self.session, self.mode = shell, session, mode
        self.glyph = ""  # the glyph in the preview
        self.caption = QtGui.QLabel("Selected glyphs (0)", self.widget)
        self.inputs.addWidget(self.caption)
        self.names_list = QtGui.QListWidget(self.widget)
        self.names_list.setAccessibleName("Selected glyphs")
        self.names_list.setUniformItemSizes(True)
        set_help(
            self.names_list,
            "Selected glyphs",
            "The glyphs selected in the Font window at the last Refresh. Click one "
            "to see it in the preview.",
        )
        self.inputs.addWidget(self.names_list, 1)
        self.masters = self.add_masters(
            mode="one or all",
            title="Master",
            on_change=self.discard,
            on_current=lambda master: self.row_selected(self.glyph, master),
        )
        self.all_masters = self.masters.all_box
        set_help(
            self.all_masters,
            "All masters",
            "Changes the selected glyphs in every master. Leave off for the "
            "highlighted master only. Locked and automatic layers are skipped.",
        )
        settings = QtGui.QHBoxLayout()
        self.process.addLayout(settings)
        self.bases = QtGui.QCheckBox("Edit composite bases", self.widget)
        self.horizontal = QtGui.QCheckBox("Horizontal hints", self.widget)
        self.vertical = QtGui.QCheckBox("Vertical hints", self.widget)
        for control, direction in (
            (self.horizontal, "Horizontal"),
            (self.vertical, "Vertical"),
        ):
            settings.addWidget(control)
            set_help(
                control,
                f"{direction} hints",
                f"Removes {direction.lower()} PostScript hints from the selected glyphs "
                "in the chosen masters. TrueType instructions stay unchanged.",
            )
            control.setChecked(True)
            control.setVisible(mode == "remove")
        settings.addWidget(self.bases)
        settings.addStretch(1)
        set_help(
            self.bases,
            "Edit composite bases",
            "Also changes hints in bases of automatic composites. FontLab may rebuild "
            "these composites and lose anchors or locks that Undo cannot restore.",
        )
        self.discard_button = discard = QtGui.QPushButton(
            "Discard preview", self.widget
        )
        set_help(
            discard,
            "Discard preview",
            "Clears the hint counts on this tab so you can refresh the selection. "
            "Changes already applied stay in the font.",
        )
        self.connect(discard.clicked, lambda *args: self.discard())
        for option in (self.bases, self.horizontal, self.vertical):
            self.connect(option.toggled, lambda *args: self.discard())
        self.connect(
            self.names_list.currentTextChanged,
            lambda name: self.row_selected(str(name), self.masters.current())
            if name
            else None,
        )
        self.rows = []
        self.table = self.add_table(
            ["Glyph", "Master", "H", "V", "New H", "New V", "Result"],
            self.row_selected,
        )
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
        self.fill_masters()
        self.list_selection()
        shell.set_actions(
            self,
            refresh=self.refresh,
            preview=self.preview,
            apply=self.apply,
            dirty=lambda: self.session.accepted is not None,
            ready=lambda: self.session.accepted is not None,
            apply_label="Autohint" if mode == "autohint" else "Remove hints",
            more=[discard],
        )

    def fill_masters(self) -> None:
        """List the masters of the bound font; the highlighted one is the target."""
        self.masters.set_masters(
            list(self.session.package().masters), self.session.master
        )

    def list_selection(self) -> None:
        """Show the selection without accepting any changes on the user's behalf."""
        master = self.session.master
        names = self.session.names
        self.caption.setText(f"Selected glyphs ({len(names)})")
        blocked = self.names_list.blockSignals(True)
        try:
            self.names_list.clear()
            self.names_list.addItems(list(names))
        finally:
            self.names_list.blockSignals(blocked)
        self.table.set_rows(
            [(name, master, (master, "", "", "", "", "")) for name in names]
        )
        self.say(
            "Preview to check the selected layers."
            if names
            else "Select glyphs in the Font window and press Refresh."
        )

    def options(self) -> tuple:
        self.session.master = self.masters.current() or self.session.master
        return (
            self.mode,
            self.masters.every(),
            bool(self.bases.isChecked()),
            bool(self.horizontal.isChecked()),
            bool(self.vertical.isChecked()),
        )

    def discard(self) -> None:
        self.session.master = self.masters.current() or self.session.master
        self.session.accepted = None
        self.rows = self.session.rows = []
        self.list_selection()

    def refresh(self) -> None:
        self.session.refresh()
        self.masters.follow(list(self.session.package().masters), self.session.master)
        self.session.master = self.masters.current() or self.session.master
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
        self.say(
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
        self.say(
            f"Changed {plural(result['layers'], 'layer')}. "
            + "; ".join(result.get("mismatches", ()))
            + " "
            + result.get("pending_note", "")
        )
        if self.shell.preview is not None:
            self.shell.preview.refresh()
        return result

    def row_selected(self, name: str, layer: str | None = None) -> None:
        self.glyph = name or self.glyph
        try:
            self.session.package()
            if self.shell.preview is not None and name:
                self.shell.preview.load(name, layer)
        except (ValueError, RuntimeError) as error:
            self.say(str(error))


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
                    "Adds PostScript hints to the listed outlines in one Undo step. "
                    "Set alignment zones and stems in Font Info first. FontLab may "
                    "also change font hint settings and node links.",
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
    except BaseException as error:
        _cleanup_failure(shell, error)
        raise
    return shell
