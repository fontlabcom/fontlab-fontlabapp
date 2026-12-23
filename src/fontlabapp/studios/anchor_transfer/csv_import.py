# this_file: src/fontlabapp/studios/anchor_transfer/csv_import.py
# SPDX-License-Identifier: Apache-2.0
"""CSV import tab: Add Anchors From File as a dry run, then one Undo step.

Reads a UTF-8 CSV (path field, Browse… and Refresh; the
original's columns, BOM and newline handling and its errors are unchanged
in ``transfer.load_table``), lists the anchor edits on the current master
and imports exactly those. Coordinates round half up to font units.
Apply writes one ``Anchor Transfer: import anchors <subject>`` Undo step.
"""

from typing import Any

from PythonQt import QtGui

from .._kerning_ui import button, get, label, line_edit, row
from . import transfer
from ._panel import AnchorPanel


class CsvPanel(AnchorPanel):
    """Add Anchors From File."""

    ACTION = "Import"
    APPLY_HELP = (
        "Adds or moves anchors on the current master of the glyphs in the CSV as one Undo step. "
        "Automatic layers are skipped. Coordinates round to whole font units."
    )
    UNDO = "import anchors"

    def build_controls(self, form: Any) -> None:
        line = QtGui.QHBoxLayout()
        form.addLayout(line)
        self.csv_path = row(
            self.widget,
            line,
            "CSV file",
            line_edit(self.widget, slot=self.contain(self.path_changed)),
            help="Enter a UTF-8 CSV path and press Return to preview the current master. "
            "Use a name or glyph column and coordinate pairs such as top_x and top_y in font units. "
            "Leave both cells blank to skip an anchor.",
        )
        self.csv_path.returnPressed.connect(lambda *args: self.tool.reload())
        button(
            self.widget,
            line,
            "Browse…",
            lambda: self.run(self.choose_csv),
            help="Choose a UTF-8 CSV file to preview anchor changes on the current master.",
        )
        self.csv_info = label(self.widget, form, transfer.CSV_INFO)
        self.records: dict = {}

    def path_changed(self) -> None:
        """Invalidate the old file immediately without reading a partial path."""
        self.clear()
        self.records.clear()
        self.allow.setChecked(False)
        self.csv_info.setText(transfer.CSV_INFO)
        self.subtitle.setText(self.empty_message())

    def choose_csv(self) -> None:
        """Choose a CSV in a file dialog, then load its preview."""
        path = QtGui.QFileDialog.getOpenFileName(
            self.widget, transfer.CSV_TITLE, "", transfer.CSV_FILTER
        )
        path = path[0] if isinstance(path, tuple) else path
        if path:
            self.csv_path.setText(str(path))
            self.tool.reload()

    def path(self) -> str:
        return str(get(self.csv_path.text)).strip()

    def target_glyphs(self) -> list[Any]:
        self.csv_info.setText(transfer.CSV_INFO)
        if not self.path():
            return []
        self.records, report = transfer.load_table(self.path())
        self.csv_info.setText(
            report.replace("; BOM removed", ". Ignored the file’s encoding marker")
            .replace("; CR/CRLF read as LF", ". Converted line endings while reading")
        )
        return transfer.csv_glyphs(self.tool.package, self.records)

    def empty_message(self) -> str:
        return "Choose a CSV file or enter its path and press Return."

    def masters(self) -> list[str]:
        return [self.tool.current]

    def planner(self, glyphs: list[Any], masters: list[str]) -> Any:
        return transfer.csv_planner(self.records, glyphs, self.tool.current)


__all__ = ["CsvPanel"]
