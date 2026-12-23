# this_file: src/fontlabapp/studios/kerning_browser/consolidated.py
# SPDX-License-Identifier: Apache-2.0
"""The retained group-peer and persistence audits in the WP03 Browser."""

from typing import Any

from PythonQt import QtGui

from fontlabapp.core.scripting import kerning_tool_backends
from fontlabapp.qt.help import set_help
from fontlabapp.studios._kerning_ui import Panel, bar_button, get, line_edit
from fontlabapp.studios.kerning_studio.session import Studio
from fontlabapp.studios.kerning_studio.tabs import GroupsTab

model = kerning_tool_backends().persistence


class GroupsPanel(Panel):
    """Reuse the exact Same Kerning Groups controller and its preview route."""

    BAR_STATUS = True

    def __init__(self, tool: Any) -> None:
        super().__init__(tool)
        self.studio = Studio(tool.shell, font=tool.font)
        self.studio.say = self.say
        self.groups = GroupsTab(self.studio, page=self.page)
        proof = bar_button(
            self.widget,
            "Proof selected glyph",
            lambda: self.run(kerning_tool_backends().group_proof.run),
            help="Opens a proof tab with the first selected glyph and others that share its left or right kerning class. Uses the FontLab selection even if you typed a different glyph.",
        )
        self.bar_buttons = (proof,)

    def say(self, text: str) -> None:
        """What the controller says; the bar shows it only while this panel is visible."""
        self.studio.status = text
        self.tool.say(text)

    def refresh(self) -> None:
        self.studio.preview = self.tool.preview
        if self.studio.reload():
            self.subtitle.setText("")
        else:
            self.subtitle.setText(self.studio.status)

    def clear(self) -> None:
        self.groups.peers = {}
        self.groups.table.set_rows([])


class PersistencePanel(Panel):
    """Audit explicit values with the original complete-source stale checks."""

    BAR_STATUS = True
    primary = "refresh"

    def __init__(self, tool: Any) -> None:
        super().__init__(tool)
        controls = QtGui.QHBoxLayout()
        self.layout.addLayout(controls)
        self.scope = self.scope_box(self.page.inputs, plain=True)
        self.page.inputs.addStretch(1)
        self.search = line_edit(
            self.widget,
            placeholder="Search master, pair, value or reason",
            slot=self.contain(self.filter_rows),
            title="Search VFJ results",
            help="Finds text in the master, pair, units per em, value or reason. Clear the field to see all results for the chosen masters.",
        )
        controls.addWidget(self.search, 1)
        self.grid = self.table(
            ["Pair", "Master", "UPM", "Value", "Reason"], self.contain(self.row_chosen)
        )
        self.grid.filter_box.setPlaceholderText("Filter these results")
        set_help(
            self.grid.view,
            "VFJ limits",
            "Flags kerning beyond twice the units per em in either direction. FontLab 9.0.9784 clipped these values when reopening VFJ files. Choose a pair to preview it in its master.",
        )
        self.rows = {}
        self.snapshot = None
        self.results = ()

    def clear(self) -> None:
        self.rows, self.snapshot, self.results = {}, None, ()
        self.grid.set_rows([])

    def refresh(self) -> None:
        self.clear()
        self.fill_scope(self.scope)
        if self.tool.package is None:
            self.subtitle.setText("Open a font first.")
            return
        snapshot = model.capture(self.tool.package)
        rows = model.report(snapshot, all_masters=get(self.scope.currentIndex) == 1)
        model.ensure_snapshot(self.tool.package, snapshot)
        self.snapshot, self.results = snapshot, rows
        self.filter_rows()

    def filter_rows(self) -> None:
        if self.snapshot is None:
            return
        rows = self.results
        query = get(self.search.text).strip().casefold()
        shown = [
            r
            for r in rows
            if query
            in " ".join(
                str(v) for v in (r.master, r.upm, r.left, r.right, r.value, r.reason)
            ).casefold()
        ]
        self.rows = {(f"{r.left}  {r.right}", r.master): r for r in shown}
        self.grid.set_rows(
            [
                (key[0], r.master, (r.master, r.upm, r.value, r.reason))
                for key, r in self.rows.items()
            ]
        )
        self.subtitle.setText(
            f"{len(shown)} of {len(rows)} pairs shown. {sum(r.at_risk for r in rows)} outside the tested VFJ range. "
            "Other values may still change when you reopen the file."
        )

    def row_chosen(self, name: str, master: str) -> None:
        row = self.rows.get((name, master))
        if row is not None:
            model.ensure_snapshot(self.tool.package, self.snapshot)
            self.tool.show_pair(row.left, row.right, row.master)
