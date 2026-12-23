# this_file: src/fontlabapp/studios/component_audit/brackets.py
# SPDX-License-Identifier: Apache-2.0
"""Brackets tab: the Scriptmix "Bracket Layers and Components" (Scripts/Reports/Bracket Layers and Components.py).

The original opened the shared App "Bracket Layer Report": every glyph
with a layer name holding both [ and ], plus every glyph that depends on
one through components, as read-only text with Refresh. This tab shows the
same capture (``brackets.native.report``) and text (``brackets.model.render``)
with the same status line; Refresh scans again. A failed scan clears the text
and shows the reason (no partial result). Read-only: no history, selection,
Output or glyph is touched.
Adapted from Reset Type Studio's Report Glyphs containing BL.py.
Copyright 2025 Fernando Díaz & Reset Type Studio. See NOTICE and additional-tools.json.
"""

from typing import Any

from PythonQt import QtGui

from fontlabapp.qt.help import set_help

from .._kerning_ui import button
from ._shared import (
    INCOMPLETE,
    MASTERS_CHANGED,
    NOT_CURRENT,
    AuditPanel,
    backends,
    hline,
)

DESCRIPTION = "Layers with [ and ] in their names and composites that use those glyphs."


class BracketsPanel(AuditPanel):
    def build_controls(self) -> None:
        self.output = QtGui.QPlainTextEdit(self.widget)
        self.output.setReadOnly(True)
        self.layout.addWidget(self.output, 1)
        set_help(
            self.output,
            "Bracket layers",
            "Lists glyphs with bracket layers in this font and composites that depend on them. "
            "Select text to copy it. Use Refresh after editing the font.",
        )
        actions = hline(self.layout)
        self.proof_button = button(
            self.widget,
            actions,
            "Open proof",
            self.open_proof,
            help="Opens the bracket-layer glyphs and all component dependants in a new Glyph tab.",
        )
        self.report: Any = None
        self.bar_buttons = (self.proof_button,)

    def open_proof(self) -> None:
        def run() -> None:
            self.check_context()
            backends().brackets.open_tab()
            self.say("Bracket-layer proof opened")

        self.run(run)

    def check_context(self, *, require_report: bool = True) -> None:
        if self.package is None or (require_report and self.report is None):
            raise ValueError(INCOMPLETE)
        active = self.tool.shell.package()
        if active is None or active.id != self.package.id:
            raise ValueError(NOT_CURRENT)
        if (tuple(str(m) for m in active.masters), str(active.master)) != self.domain:
            raise ValueError(MASTERS_CHANGED)

    def clear_view(self) -> None:
        self.report = None
        self.output.clear()

    def refresh(self) -> None:
        self.clear()
        if self.tool.package is None:
            self.subtitle.setText("Open a font first.")
            self.note("")
            return
        self.package = self.tool.package
        self.domain = (
            tuple(str(m) for m in self.package.masters),
            str(self.package.master),
        )
        self.check_context(require_report=False)
        self.subtitle.setText(DESCRIPTION)
        found = backends()
        report = found.bracket_report()
        self.report = report
        self.check_context()
        self.output.setPlainText(found.brackets.render(report))
        self.note(
            f"Checked {report.glyph_count} glyphs. Affected {report.total}. Refresh after changes."
        )

    def failed(self, error: BaseException) -> None:
        super().failed(error)
        self.note(str(error))


__all__ = ["DESCRIPTION", "BracketsPanel"]
