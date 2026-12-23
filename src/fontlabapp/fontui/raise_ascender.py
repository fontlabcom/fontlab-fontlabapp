# this_file: src/fontlabapp/fontui/raise_ascender.py
# SPDX-License-Identifier: Apache-2.0
# Original MIT provenance and attribution remain in NOTICE and immutable Scriptmix records.
"""Raise Ascender shell tab using the original ordered capture and writer."""

from time import monotonic
from typing import Any

from PythonQt import QtGui

from fontlabapp.contours.raise_ascender.model import plan
from fontlabapp.contours.raise_ascender.native import Backend
from fontlabapp.core.edit_guards import append_note
from fontlabapp.core.scripting import _native_id, _selection_action
from fontlabapp.masters.layers.selection import _require_foreground
from fontlabapp.masters.layers.writer import plural
from fontlabapp.qt.help import set_help
from fontlabapp.qt.properties import value
from .fly_page import FlyPage
from .lifecycle import Owned
from .outline_group import discard_button
from .table import GlyphTable


class RaiseAscender(Owned):
    """Keep repeated layer occurrences and per-occurrence Undo from the original."""

    def __init__(self, studio: Any, backend: Any = None) -> None:
        super().__init__(studio.shell.widget)
        self.studio = studio
        self._package = studio.package()
        self.backend = backend
        self.accepted, self.message = None, "Ready."
        tabs = studio.shell.tabs
        self.connect(tabs.currentChanged, lambda *args: self._tab_opened())
        self.page = FlyPage(self.widget, say=studio.shell.set_status)
        self.layout.addWidget(self.page.widget)
        self.page.areas["process"].setMinimumWidth(480)
        line = QtGui.QHBoxLayout()
        self.page.process.addLayout(line)
        line.addWidget(QtGui.QLabel("Raise by", self.widget))
        self.amount = QtGui.QLineEdit("10", self.widget)
        self.amount.setAccessibleName("Raise amount")
        self.amount.setFixedWidth(72)
        line.addWidget(self.amount)
        set_help(
            self.amount,
            "Raise by",
            "Moves nodes and handles more than 10 units above each master’s x-height by this many font units. Negative values lower them. Components stay in place.",
        )
        line.addStretch(1)
        inputs = self.page.inputs
        inputs.addWidget(QtGui.QLabel("Glyphs", self.widget))
        note = QtGui.QLabel(
            "Preview Changes reads the glyphs selected in FontLab.", self.widget
        )
        note.setWordWrap(True)
        inputs.addWidget(note)
        layers = QtGui.QLabel("Layers", self.widget)
        inputs.addWidget(layers)
        self.scope = QtGui.QComboBox(self.widget)
        self.scope.setAccessibleName("Raise scope")
        self.scope.addItems(["Selected layers", "All layers of first glyph"])
        inputs.addWidget(self.scope)
        inputs.addStretch(1)
        set_help(
            self.scope,
            "Layers",
            "Use each selected layer in order, including repeats, or all foreground layers of the first selected glyph. Skip locked and automatic layers.",
            label=layers,
        )
        self.table = GlyphTable(["Glyph", "Layer", "Nodes", "Moved"], self.widget)
        studio.shell.embed(self.table)
        self.page.process.addWidget(self.table.widget, 1)
        self.connect(self.table.row_selected, self.row_chosen)
        discard = discard_button(studio.shell)
        studio.shell.task_of_page[self.widget] = self
        studio.shell.action_bar.removeWidget(discard)
        studio.shell.set_actions(
            self.widget,
            refresh=self.discard,
            preview=self.preview,
            apply=self.apply,
            dirty=lambda: self.accepted is not None,
            ready=lambda: (
                self.accepted is not None and self.inputs() == self.accepted[0]
            ),
            apply_label="Raise Ascenders",
            more=(discard,),
        )

    def say(self, text: str) -> None:
        self.message = text
        self.studio.shell.set_status(text)

    def _tab_opened(self) -> None:
        """Later the window itself shows the last text of the tab again."""
        if self.studio.shell.status_of() is None:
            self.show_status()

    def show_status(self) -> None:
        """Replace the status of the tab that was in front."""
        if value(self.widget, "isVisible"):
            self.studio.shell.set_status(self.message)

    def require_target(self) -> None:
        if self._package is None or _native_id(self.studio.package()) != _native_id(
            self._package
        ):
            raise ValueError("The active font changed. Reopen the studio.")

    def row_chosen(self, name: str, layer: str) -> None:
        try:
            self.require_target()
            if self.studio.preview is not None:
                self.studio.preview.load(name, layer)
        except (ValueError, RuntimeError) as error:
            self.studio.shell.set_status(str(error))

    def inputs(self) -> tuple[str, bool]:
        return str(value(self.amount, "text")), int(
            value(self.scope, "currentIndex")
        ) == 1

    @_selection_action()
    def preview(self) -> None:
        """Read and stage the exact ordered operation without writing any layer."""
        self.accepted = None
        self.require_target()
        amount, every = self.inputs()
        deadline = monotonic() + 5
        if self.backend is None:
            self.backend = Backend()
        before = self.backend.capture(every, deadline)
        _require_foreground(before.rows)
        steps = plan(tuple(row.source for row in before.rows), amount, deadline)
        self.table.set_rows(
            [
                (
                    row.name,
                    str(row.layer.name),
                    (str(row.layer.name), len(step.before), step.changed),
                )
                for row, step in zip(before.rows, steps, strict=True)
            ]
        )
        changed = sum(step.changed for step in steps)
        if before.rows and self.studio.preview is not None:
            row = before.rows[0]
            self.studio.preview.load(row.name, str(row.layer.name))
        if changed:
            self.accepted = ((amount, every), before)
        message = (
            f"{changed} node moves in this preview."
            if changed
            else "Nothing to change."
        )
        self.say(f"{message} {before.skipped}".strip())

    @_selection_action()
    def ready(self) -> bool:
        self.require_target()
        if self.accepted is None or self.inputs() != self.accepted[0]:
            return False
        current = self.backend.capture(self.inputs()[1], monotonic() + 5)
        _require_foreground(current.rows)
        return current == self.accepted[1]

    @_selection_action()
    def apply(self) -> None:
        """Use the existing writer's preflight, partial-failure and Undo policies."""
        try:
            if not self.ready():
                raise ValueError("Preview the unchanged target before applying.")
        finally:
            self.accepted = None
        amount, every = self.inputs()
        disclosure = {"pending_updates": (), "pending_note": ""}
        try:
            result = self.backend.execute(amount, every, disclosure=disclosure)
        except Exception as error:
            raise RuntimeError(append_note(str(error), disclosure)) from error
        self.say(
            append_note(
                f"Moved {plural(result['nodes'], 'node')} across {plural(result['occurrences'], 'layer selection')}. "
                f"{plural(result['undo_steps'], 'Undo step')}. {result.get('skipped', '')} {result.get('undo_note', '')}".strip(),
                disclosure,
            )
        )

    def discard(self) -> None:
        self.accepted = None
        self.table.set_rows([])
        self.say("Preview discarded. The font is unchanged.")

    def close(self) -> None:
        if hasattr(self, "page"):
            self.page.close()
        super().close()
