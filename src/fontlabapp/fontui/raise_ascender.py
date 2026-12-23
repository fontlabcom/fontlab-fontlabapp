# this_file: src/fontlabapp/fontui/raise_ascender.py
# SPDX-License-Identifier: Apache-2.0
# Original MIT provenance and attribution remain in NOTICE and immutable Scriptmix records.
"""Raise Ascender shell tab using the original ordered capture and writer."""

from time import monotonic
from typing import Any

from PythonQt import QtCore, QtGui

from fontlabapp.contours.raise_ascender.model import plan
from fontlabapp.contours.raise_ascender.native import Backend
from fontlabapp.core.edit_guards import append_note
from fontlabapp.core.scripting import _native_id, _selection_action
from fontlabapp.masters.layers.selection import _require_foreground
from fontlabapp.masters.layers.writer import plural
from fontlabapp.qt.help import set_help
from fontlabapp.qt.properties import value
from .lifecycle import Owned
from .table import GlyphTable


class RaiseAscender(Owned):
    """Keep repeated layer occurrences and per-occurrence Undo from the original."""

    def __init__(self, studio: Any, backend: Any = None) -> None:
        super().__init__(studio.shell.widget)
        self.studio = studio
        self._package = studio.package()
        self.backend = backend
        self.accepted = None
        note = QtGui.QLabel(
            "Select glyphs, then preview nodes above the x-height plus 10 units. "
            "Each selected layer has its own Undo step.",
            self.widget,
        )
        note.setWordWrap(True)
        self.layout.addWidget(note)
        line = QtGui.QHBoxLayout()
        self.layout.addLayout(line)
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
        line.addWidget(QtGui.QLabel("Layers", self.widget))
        self.scope = QtGui.QComboBox(self.widget)
        self.scope.setAccessibleName("Raise scope")
        self.scope.addItems(["Selected layers", "First glyph, all foreground layers"])
        line.addWidget(self.scope)
        set_help(
            self.scope,
            "Layers",
            "Use each selected layer in order, including repeats, or all foreground layers of the first selected glyph. Skip locked and automatic layers.",
        )
        self.table = GlyphTable(["Glyph", "Layer", "Nodes", "Moved"], self.widget)
        studio.shell.embed(self.table)
        self.layout.addWidget(self.table.widget)
        self.connect(self.table.row_selected, self.row_chosen)
        discard = QtGui.QPushButton("Discard preview", self.widget)
        self.connect(discard.clicked, lambda *args: self.discard())
        set_help(
            discard,
            "Discard preview",
            "Clears the proposed moves without changing any nodes.",
        )
        self.layout.addWidget(discard, 0, QtCore.Qt.AlignLeft)
        studio.shell.set_actions(
            self,
            refresh=self.discard,
            preview=self.preview,
            apply=self.apply,
            dirty=lambda: self.accepted is not None,
            ready=lambda: (
                self.accepted is not None and self.inputs() == self.accepted[0]
            ),
            apply_label="Raise Ascenders",
        )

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
        self.studio.shell.set_status(f"{message} {before.skipped}".strip())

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
        self.studio.shell.set_status(
            append_note(
                f"Moved {plural(result['nodes'], 'node')} across {plural(result['occurrences'], 'layer selection')}. "
                f"{plural(result['undo_steps'], 'Undo step')}. {result.get('skipped', '')} {result.get('undo_note', '')}".strip(),
                disclosure,
            )
        )

    def discard(self) -> None:
        self.accepted = None
        self.table.set_rows([])
        self.studio.shell.set_status("Preview discarded. The font is unchanged.")
