# this_file: src/fontlabapp/proof/reports/ui.py
# SPDX-License-Identifier: Apache-2.0
"""Owned plain-text snapshots on the existing NamesDialog lifecycle."""

import json
import sys
from contextlib import suppress
from typing import Any

from fontlabapp.glyphs.names.ui import NamesDialog, QtGui
from fontlabapp.qt.help import set_help
from fontlabapp.core.scripting import connect_guarded, show_script_dialog


def _small_caps(report: dict) -> str:
    """Keep the original group order and list each affected glyph by name."""
    labels = {
        "excluded_nonexporting": "Excluded from export",
        "unclassified": "Unknown case",
        "unknown_mapping": "Unknown character",
        "missing_lowercase_smallcaps": "No small cap for lowercase",
        "missing_uppercase_smallcaps": "No small cap for capital",
        "orphan_smallcaps": "No capital or lowercase partner",
        "missing_smallcap_capitals": "No capital partner",
        "missing_smallcap_lowercase": "No lowercase partner",
        "legacy_capitals_without_smallcaps": "No lowercase .sc partner",
        "legacy_lowercase_without_smallcaps": "No .sc partner",
    }
    lines = [
        f"{name}  ·  {label}"
        for key, label in labels.items()
        for name in report.get(key, ())
    ]
    for key, issue in (
        ("kerning_mismatches", "Different"),
        ("unknown_groups", "Unclear"),
    ):
        for row in report.get(key, ()):
            lines.append(
                f"{row['glyph']}  ·  {issue} {row['side']} kerning class compared with {row['capital']}"
            )
    return "\n".join(lines) or "No small-cap issues found."


def _case_pairs(report: dict) -> str:
    labels = {
        "excluded_ligature": "skipped ligature",
        "excluded_math": "skipped math symbol",
        "unknown_mapping": "unknown character",
    }
    lines = []
    for font in report["fonts"]:
        lines.append(f"{font['label']} — {font['master']}")
        for row in font["report"]["rows"]:
            status = row["status"]
            if status == "missing":
                result = f"missing {row['direction']}"
            elif status == "export_mismatch":
                result = f"{row['counterpart']} is excluded from export"
            elif status == "matched":
                result = f"matched {row['counterpart']}"
            else:
                result = labels.get(status, status)
            if row.get("metadata_unknown"):
                result += "  ·  unknown category"
            lines.append(f"{row['glyph']}  ·  {result}")
        lines.append("")
    return "\n".join(lines) or "No fonts to compare."


class ReportDialog(NamesDialog):
    """Display detached values, with no active-font lookup or mutation callbacks."""

    def __init__(self, parent: Any, title: str, key: str, text: str) -> None:
        super().__init__(parent, title, key)
        self._released = False
        try:
            self.report = json.loads(text)
            self.setModal(False)
            self.setMinimumWidth(0)
            self.subtitle.setText("Run the check again after editing the font.")
            self.editor = QtGui.QPlainTextEdit(self)
            self.editor.setReadOnly(True)
            self.root.addWidget(self.editor, 1)
            footer = QtGui.QHBoxLayout()
            self.root.addLayout(footer)
            summary = None
            help_text = "Select text to copy the results as JSON. This report keeps the values from the last check."
            if key == "report_smallcap_consistency":
                summary = _small_caps(self.report)
                help_text = "Lists missing small-cap partners across the font and compares kerning classes in the checked master."
            elif key == "case_coverage_details":
                summary = _case_pairs(self.report)
                help_text = "Lists each checked glyph and its case partner or the reason it could not be matched, grouped by font."
            if summary is not None:
                self.full = QtGui.QCheckBox("Full JSON", self)
                footer.addWidget(self.full)
                set_help(
                    self.full,
                    "Full JSON",
                    "Shows all values from the same check for copying. Turn off to return to the glyph list.",
                )
                connect_guarded(
                    self,
                    self.full.toggled,
                    lambda checked: (
                        None
                        if self._released
                        else self.editor.setPlainText(text if checked else summary)
                    ),
                )
            self.editor.setPlainText(summary if summary is not None else text)
            set_help(self.editor, "Results", help_text, label=self.subtitle)
            self.editor.setFocus()
            footer.addStretch(1)
            self.close_button = QtGui.QPushButton("Close", self)
            set_help(
                self.close_button,
                "Close",
                "Closes these results without closing the font or any proof tabs.",
            )
            footer.addWidget(self.close_button)
            connect_guarded(
                self,
                self.close_button.clicked,
                lambda *args: None if self._released else self.close(),
            )
            self._completion_lifetime.on_destroyed.append(self._release)
            if parent is not None:
                connect_guarded(self, parent.destroyed, lambda *args: self._release())
            self.resize(560, 400)
        except BaseException:
            self._release()
            self.deleteLater()
            raise

    def _release(self) -> None:
        """Disconnect plain Python callbacks before parent or dialog deletion."""
        if self._released:
            return
        self._released = True
        for signal, slot in self._connections:
            with suppress(Exception):
                signal.disconnect(slot)
        self._connections.clear()
        windows = getattr(sys, "_fontlab_samples", {})
        if windows.get(self._key) is self:
            windows.pop(self._key)

    def closeEvent(self, event: Any) -> None:
        """Release owned callbacks before the standard native close/deletion."""
        self._release()
        super().closeEvent(event)


def show(text: str, title: str, key: str) -> Any:
    """Use the common registry for replacement and native-window ownership."""
    created = []

    def build(parent: Any) -> ReportDialog:
        dialog = ReportDialog(parent, title, key, text)
        created.append(dialog)
        return dialog

    try:
        return show_script_dialog(build, key)
    except BaseException:
        for dialog in created:
            dialog._release()
            with suppress(Exception):
                dialog.close()
            dialog.deleteLater()
        raise
