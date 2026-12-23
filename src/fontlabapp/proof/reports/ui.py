# this_file: src/fontlabapp/proof/reports/ui.py
# SPDX-License-Identifier: Apache-2.0
"""The report window: tables and JSON text of detached values, in the Fly layout.

Used by ``proof.reports.model.show_report``. The window keeps the NamesDialog lifecycle.
"""

import json
import logging
import sys
from contextlib import suppress
from pathlib import Path
from typing import Any

from fontlabapp.core.scripting import connect_guarded, current_package, show_script_dialog
from fontlabapp.fontui import current_font
from fontlabapp.fontui.hosting import add_preview, host_fly, open_fly
from fontlabapp.fontui.table import GlyphRow, GlyphTable
from fontlabapp.fontui.ttext import TText
from fontlabapp.glyphs.names.ui import NamesDialog, QtGui
from fontlabapp.qt.help import set_help

from .tables import Section, case_pairs, sections, small_caps

_LOG = logging.getLogger(__name__)
_SMALL_ROWS = 12  # a report without a longer table opens in a small window
_NOTE = "These are the values from the last check. Run it again after you edit the font."


class ReportDialog(NamesDialog):
    """Display detached values, with no mutation callbacks.

    ``glyphs=True`` says that the glyph names belong to the current font; then a
    preview shows the glyphs of the selected row. Reports about other fonts leave
    it out, because the preview would show the wrong glyphs.
    """

    def __init__(
        self, parent: Any, title: str, key: str, text: str, glyphs: bool = False
    ) -> None:
        super().__init__(parent, title, key)
        self._released = False
        self.fly: Any = None
        try:
            self.report = json.loads(text)
            self.json_text = text
            self.setModal(False)
            self.setMinimumWidth(0)
            self.subtitle.hide()  # the status line of the action bar says it
            if key == "report_smallcap_consistency":
                self.sections, glyphs = small_caps(self.report), True
            elif key == "case_coverage_details":
                self.sections, glyphs = case_pairs(self.report), True
            else:
                self.sections = sections(self.report)
            named = any(any(section.glyphs) for section in self.sections)
            font = self._preview_font() if glyphs and named else None
            view = None if font is None else "text"
            longest = max(len(section.rows) for section in self.sections)
            big = view is not None or longest > _SMALL_ROWS
            self.fly = host_fly(self, title, view, big=big)
            self.status, self.close_button = self.fly.status, self.fly.close_button
            if view:
                add_preview(self.fly, TText(font, self.fly.preview_box, text=""))
            self._build_page()
            self._build_actions()
            self._open_section(font)
            self._completion_lifetime.on_destroyed.append(self._release)
            if parent is not None:
                connect_guarded(self, parent.destroyed, lambda *args: self._release())
        except BaseException:
            self._release()
            self.deleteLater()
            raise

    def _preview_font(self) -> Any:
        """The current font, or None when it is not the one in the report.

        The report matters more than its preview, so a failed read leaves only the preview out.
        """
        try:
            current = self.report.get("current_id")
            if current is not None:
                package = current_package()
                if package is None or package.id != current:
                    return None
            return current_font()
        except Exception as error:  # noqa: BLE001 - see above
            _LOG.warning("report preview left out: %s", error)
            return None

    def _build_page(self) -> None:
        """The parts of the report at the left, the table or the JSON text in the middle."""
        self.page = page = self.fly.add_page("Report")
        self.parts = None
        self._rows: dict[int, int] = {}  # the selected row of each part
        if len(self.sections) > 1:
            self.parts = QtGui.QListWidget(page.widget)
            self.parts.setAccessibleName("Contents")
            for section in self.sections:
                self.parts.addItem(f"{section.title} ({len(section.rows)})")
            set_help(
                self.parts, "Contents", "Click a part of the report to see its rows."
            )
            page.inputs.addWidget(self.parts, 1)
            self.parts.setCurrentRow(0)
            self.fly.connect(self.parts.currentRowChanged, self._show_section)
        self.stack = QtGui.QStackedWidget(page.widget)
        self.tables = [self._make_table(section) for section in self.sections]
        self.editor = QtGui.QPlainTextEdit(page.widget)
        self.editor.setReadOnly(True)
        self.editor.setPlainText(self.json_text)
        set_help(
            self.editor,
            "Full JSON",
            "The complete report with every value from the check. Select text to copy a part of it.",
        )
        self.stack.addWidget(self.editor)
        page.process.addWidget(self.stack, 1)

    def _make_table(self, section: Section) -> Any:
        table = GlyphTable(section.columns, self.stack)
        self.stack.addWidget(self.page.embed(table))
        table.layout.setContentsMargins(0, 0, 0, 0)
        # The last column takes the spare width; a number at its far end is hard to read.
        table.text_columns = (len(section.columns) - 1,)
        table.filter_box.setVisible(len(section.rows) > _SMALL_ROWS)
        table.set_rows(
            [
                GlyphRow(row[0], str(number), tuple(row[1:]))  # the "layer" is the row number
                for number, row in enumerate(section.rows)
            ]
        )
        table.filter_box.setAccessibleName("Filter rows")
        set_help(
            table.view,
            "Results",
            "The values from the last check. Click a column title to sort. "
            "When the report names glyphs of this font, click a row to see them in the preview.",
        )
        table.row_selected.connect(lambda name, number: self._row_chosen(int(number)))
        return table

    def _build_actions(self) -> None:
        """Copy, Save and the JSON switch; they never read the font."""
        self.full = QtGui.QPushButton("Full JSON", self.fly.widget)
        self.full.setCheckable(True)
        self.save_button = QtGui.QPushButton("Save…", self.fly.widget)
        self.copy_button = QtGui.QPushButton("Copy", self.fly.widget)
        set_help(
            self.full,
            "Full JSON",
            "Shows all values of this report as one text. Click again to return to the table.",
        )
        set_help(
            self.save_button, "Save", "Saves the complete report as a JSON text file."
        )
        set_help(
            self.copy_button,
            "Copy",
            "Copies the table on show: one line for each row, with tabs between the "
            "columns. While Full JSON is on, it copies the complete report as JSON text.",
        )
        self.fly.connect(self.full.toggled, lambda *args: self._show_current())
        self.fly.connect(self.save_button.clicked, lambda *args: self.save())
        self.fly.connect(self.copy_button.clicked, lambda *args: self.copy())
        self.fly.set_actions(
            self.page,
            more=[self.full, self.save_button, self.copy_button],
            primary=self.copy_button,
        )

    def _open_section(self, font: Any) -> None:
        """Start with the summary, or with the first glyphs when there is a preview."""
        first = 0
        if font is not None:
            first = next(i for i, s in enumerate(self.sections) if any(s.glyphs))
        self._show_section(first)
        if self.parts is not None:
            self.parts.setCurrentRow(first)
        if font is not None:
            self.tables[first].view.selectRow(0)

    def _show_section(self, number: int) -> None:
        if number < 0:
            return
        self.current = number
        self._show_current()

    def _show_current(self) -> None:
        full = self.full.isChecked()
        if self.parts is not None:
            self.parts.setEnabled(not full)
        self.stack.setCurrentWidget(
            self.editor if full else self.tables[self.current].widget
        )
        section = self.sections[self.current]
        self.fly.set_status(section.note or _NOTE)
        if self.fly.preview is not None and not full:
            self._show_glyphs(section, self._rows.get(self.current, 0))

    def _row_chosen(self, number: int) -> None:
        self._rows[self.current] = number
        self._show_glyphs(self.sections[self.current], number)

    def _show_glyphs(self, section: Section, number: int) -> None:
        if self.fly.preview is None:
            return
        names = section.glyphs[number] if number < len(section.glyphs) else ()
        self.fly.preview.set_text("".join("/" + name for name in names))

    def copy(self) -> None:
        """The table on show as lines with tabs, or the whole report as JSON."""
        if self.full.isChecked():
            text, said = self.json_text, "Copied the report as JSON text."
        else:
            section = self.sections[self.current]
            rows = [section.columns, *section.rows]
            text = "\n".join(  # a tab or a line break in a cell would shift the columns
                "\t".join(" ".join(str(cell).split()) for cell in row) for row in rows
            )
            said = f"Copied {section.title} as text with tabs."
        QtGui.QApplication.clipboard().setText(text)
        self.fly.set_status(said)

    def save(self, path: str | None = None) -> None:
        """Write the JSON text to ``path``, or ask for a file."""
        if path is None:
            chosen = QtGui.QFileDialog.getSaveFileName(
                self, "Save report", "report.json", "JSON (*.json)"
            )
            path = chosen[0] if isinstance(chosen, (tuple, list)) else chosen
        if not path:
            return
        try:
            Path(str(path)).write_text(self.json_text, encoding="utf-8")
        except OSError as error:
            self.fly.set_status(f"Not saved: {error}")
            return
        self.fly.set_status(f"Saved {Path(str(path)).name}.")

    def _release(self) -> None:
        """Disconnect plain Python callbacks before parent or dialog deletion."""
        if self._released:
            return
        self._released = True
        for signal, slot in self._connections:
            with suppress(Exception):
                signal.disconnect(slot)
        self._connections.clear()
        if self.fly is not None and not self.fly.closed:
            self.fly.close()
        windows = getattr(sys, "_fontlab_samples", {})
        if windows.get(self._key) is self:
            windows.pop(self._key)

    def closeEvent(self, event: Any) -> None:
        """Release owned callbacks before the standard native close/deletion."""
        self._release()
        super().closeEvent(event)


def show(text: str, title: str, key: str, glyphs: bool = False) -> Any:
    """Use the common registry for replacement and native-window ownership."""
    created = []

    def build(parent: Any) -> ReportDialog:
        dialog = ReportDialog(parent, title, key, text, glyphs)
        created.append(dialog)
        return dialog

    try:
        dialog = show_script_dialog(build, key)
        if dialog in created:  # a refused old window stays as it is
            open_fly(dialog.fly, dialog)
        return dialog
    except BaseException:
        for dialog in created:
            dialog._release()
            with suppress(Exception):
                dialog.close()
            dialog.deleteLater()
        raise
