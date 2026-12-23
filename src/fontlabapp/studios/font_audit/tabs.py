# this_file: src/fontlabapp/studios/font_audit/tabs.py
# SPDX-License-Identifier: Apache-2.0
"""Font Audit tabs: Overview, Glyph table, Coverage, Empty and Unreferenced.

What: plain Qt widgets over the shared ``Studio``. Lists use the shared
sortable ``GlyphTable``; choosing a row shows its glyphs in the read-only
TMetrics preview (contract §1.8). Buttons name their action. Overview also
holds Label Statistics (mark colour and name suffix groups): like the
Overview cards it summarises the whole font, and its row click selects that
group as the original did. Nothing here edits the font or calls history.
Used by ``fontlabapp.studios.font_audit`` (tab builders).
"""

import pathlib
from collections.abc import Callable
from typing import Any

from PythonQt import QtGui

import fontlabapp.fontui as fontui

from fontlabapp.qt.help import set_help

from .._kerning_ui import button as _button, check as _check, label as _label
from .._kerning_ui import combo, get as _get, line_edit, row
from . import model
from .session import APP, ERRORS, Studio

NO_FONT = "Open a font first."
SELECT = "Select in Font window"


def _row(name: str, layer: Any, values: tuple) -> tuple:
    """A ``GlyphTable`` row ``(glyph_name, layer, values)``."""
    return (name, layer, tuple(values))


def _visible(table: Any) -> list[int]:
    """Visible source rows in font order, regardless of sorting."""
    return [
        i
        for i in range(len(table.rows))
        if table.proxy.mapFromSource(table.model.index(i, 0)).isValid()
    ]


def _clipboard(text: str) -> None:
    QtGui.QApplication.clipboard().setText(text)


class Tab:
    """A tab widget bound to the studio; ``refresh`` runs after every reload."""

    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.widget = QtGui.QWidget()
        self.layout = QtGui.QVBoxLayout(self.widget)
        self.subtitle = _label(self.widget, self.layout)
        studio.views.append(self.refresh)

    def table(
        self, columns: list[str], slot: Callable[..., Any], layout: Any = None
    ) -> Any:
        table = fontui.glyph_table(columns, self.widget)
        table.row_selected.connect(slot)
        (layout if layout is not None else self.layout).addWidget(
            self.studio.shell.embed(table), 1
        )
        return table

    def refresh(self) -> None:  # pragma: no cover - overridden
        pass

    def rescan(self) -> None:
        """Re-read native records for a changed report filter."""
        self.studio.capture()
        self.refresh()

    def current_report(self) -> Any:
        """Read the scanned document again before selecting or exporting."""
        self.studio.check(self.package_id)
        cat = self.studio.read(self.studio.package())
        self.studio.check(self.package_id)
        if cat is None:
            raise ValueError("Refresh the report.")
        return cat

    def run(self, action: Callable[[], Any]) -> Any:
        """Run a button action; a refusal goes to the status line."""
        try:
            return action()
        except ERRORS as error:
            self.studio.say(f"{APP}: {error}")
            return None


class OverviewTab(Tab):
    """Font Overview cards and master metrics, plus Label Statistics."""

    def __init__(self, studio: Studio) -> None:
        super().__init__(studio)
        self.cards_label = _label(self.widget, self.layout)
        self.metrics = self.table(list(model.METRIC_COLUMNS), lambda *args: None)
        self.note = _label(self.widget, self.layout)
        self.label_title = _label(self.widget, self.layout)
        set_help(
            self.subtitle,
            "Font",
            "The family, units per em and current master used for this report.",
        )
        set_help(
            self.note,
            "Glyph counts",
            model.OVERVIEW_STATUS
            + " A glyph can count in both. The Empty tab checks contours only.",
        )
        set_help(
            self.label_title,
            "Glyph groups",
            "Choose a mark colour or name suffix below to select that group in the Font window.",
        )
        set_help(
            self.metrics.view,
            "Master metrics",
            "Compare vertical metrics in font units and kerning pair counts across all masters.",
            label=self.cards_label,
        )
        self.add = _check(
            self.widget,
            self.layout,
            "Add to selection",
            False,
            help="Keep the current Font window selection when choosing a mark colour or name suffix. "
            "Otherwise the chosen group replaces it.",
        )
        groups = QtGui.QHBoxLayout()
        self.layout.addLayout(groups, 1)
        self.marks_table = self.table(
            ["Mark colour", "Glyphs"], self.mark_chosen, groups
        )
        self.suffix_table = self.table(
            ["Name suffix", "Glyphs"], self.suffix_chosen, groups
        )
        set_help(
            self.marks_table.view,
            "Mark colour",
            "Choose a colour to preview and select every glyph with that mark in the Font window.",
        )
        set_help(
            self.suffix_table.view,
            "Name suffix",
            "Choose a suffix to preview and select all matching glyphs in the Font window. "
            "The suffix starts at the first dot after the first character.",
        )
        self.cards: dict[str, Any] = {}
        self.marks: list = []
        self.suffixes: list = []
        self.package_id: Any = None

    def refresh(self) -> None:
        cat = self.studio.catalogue
        self.package_id = None
        self.marks, self.suffixes = [], []
        if cat is None:
            self.cards = {}
            self.subtitle.setText(NO_FONT)
            self.cards_label.clear()
            self.note.clear()
            self.label_title.clear()
            for table in (self.metrics, self.marks_table, self.suffix_table):
                table.set_rows([])
            return
        self.cards = model.overview_cards(cat)
        self.subtitle.setText(model.subtitle(cat))
        self.cards_label.setText(
            "   ".join(f"{key}: {value:,}" for key, value in self.cards.items())
        )
        package = self.studio.package()
        rows = self.studio.metrics(package) if package is not None else []
        self.metrics.set_rows(
            [
                _row(row[0], None, (*(model.metric_text(v) for v in row[1:5]), row[5]))
                for row in rows
            ]
        )
        self.note.setText(model.OVERVIEW_STATUS)
        labels = model.font_labels(cat)
        self.marks, self.suffixes = model.statistics(labels)
        self.label_title.setText(
            model.label_subtitle(labels, self.marks, self.suffixes)
        )
        self.marks_table.set_rows(
            [_row(model.mark_label(m), None, (len(n),)) for m, n in self.marks]
        )
        for i, (mark, _) in enumerate(self.marks):
            colour = model.mark_rgb(mark)
            if colour:
                mode, *values = colour
                pixmap = QtGui.QPixmap(14, 14)
                pixmap.fill(
                    QtGui.QColor.fromHsl(*values)
                    if mode == "hsl"
                    else QtGui.QColor(*values)
                )
                self.marks_table.model.item(i, 0).setIcon(QtGui.QIcon(pixmap))
        self.suffix_table.set_rows(
            [_row(s or "(no suffix)", None, (len(n),)) for s, n in self.suffixes]
        )
        self.package_id = cat.package_id

    def mark_chosen(self, label: str, *args: Any) -> None:
        index = [model.mark_label(m) for m, _ in self.marks]
        self.run(
            lambda: self.select_group(
                self.marks, index.index(label) if label in index else -1
            )
        )

    def suffix_chosen(self, label: str, *args: Any) -> None:
        index = [s or "(no suffix)" for s, _ in self.suffixes]
        self.run(
            lambda: self.select_group(
                self.suffixes, index.index(label) if label in index else -1
            )
        )

    def select_group(self, groups: list, row: int) -> list[str] | None:
        """Select a mark or suffix group, optionally keeping the current selection (Label Statistics)."""
        cat = self.current_report()
        if not 0 <= row < len(groups):
            return None
        marks, suffixes = model.statistics(model.font_labels(cat))
        if groups != (marks if groups is self.marks else suffixes):
            raise ValueError("Labels changed. Refresh the report.")
        _key, names = groups[row]
        self.studio.show_glyphs(names)
        selected = self.studio.select(
            names, self.package_id, add=bool(_get(self.add.isChecked))
        )
        self.studio.say(f"Selected {len(selected)} glyph{model.plural(len(selected))}")
        return selected


class GlyphTableTab(Tab):
    """Glyph Table CSV: scope, sortable table, Copy CSV and Export CSV."""

    def __init__(
        self, studio: Studio, clipboard: Callable[[str], Any] = _clipboard
    ) -> None:
        super().__init__(studio)
        self.clipboard = clipboard
        self.selection: list[str] = []
        self.header: list[str] = []
        self.rows: list[list[Any]] = []
        self.last_result: dict | None = None
        form = QtGui.QHBoxLayout()
        self.layout.addLayout(form)
        self.scope = row(
            self.widget,
            form,
            "Glyphs",
            combo(self.widget, ()),
            help="Choose the whole font or read the current Font window selection. "
            "Refresh starts with all glyphs if fewer than two are selected.",
        )
        self.path = row(
            self.widget,
            form,
            "File",
            line_edit(self.widget, placeholder=model.CSV_DEFAULT),
            help="Enter the CSV file path. Export replaces any existing file at this path.",
        )
        _button(
            self.widget,
            form,
            "Choose…",
            self.choose,
            help="Choose a destination for the CSV file. Export CSV writes the file.",
        )
        self.chooser: Any = None
        self.view: Any = None
        self._replace_table(["glyph"])
        buttons = QtGui.QHBoxLayout()
        self.layout.addLayout(buttons)
        self.copy_button = _button(
            self.widget,
            buttons,
            "Copy CSV",
            lambda: self.run(self.copy),
            help="Copies the visible rows in font order.",
        )
        self.export_button = _button(
            self.widget,
            buttons,
            "Export CSV",
            lambda: self.run(self.export),
            help="Writes visible rows as UTF-8 CSV in font order. "
            "An existing file is replaced and FontLab cannot undo this.",
        )
        self.scope.currentIndexChanged.connect(lambda *args: self.run(self.rescan))
        self.path.textChanged.connect(lambda *args: self.update_buttons())

    def rescan(self) -> None:
        self.studio.capture()
        self.refresh(_get(self.scope.currentIndex))

    def refresh(self, scope: int | None = None) -> None:
        """Publish the new CSV snapshot only after the table displays it."""
        self.header, self.rows = [], []
        self.copy_button.setEnabled(False)
        self.export_button.setEnabled(False)
        self.package_id = None
        cat = self.studio.catalogue
        try:
            self.selection = self.studio.selection() if cat is not None else []
            self.scope.blockSignals(True)
            try:
                self.scope.clear()
                self.scope.addItem("All glyphs")
                self.scope.addItem(f"Selected glyphs ({len(self.selection)})")
                self.scope.setCurrentIndex(
                    int(len(self.selection) > 1) if scope is None else scope
                )
            finally:
                self.scope.blockSignals(False)
            if cat is None:
                self.subtitle.setText(NO_FONT)
                self._replace_table(["glyph"])
                self.view.set_rows([])
                return
            header, rows = model.table(cat, self.names())
            self._replace_table(header)
            self.view.set_rows([_row(row[0], None, tuple(row[1:])) for row in rows])
            self.subtitle.setText(model.table_subtitle(cat, rows))
            self.header, self.rows = header, rows
            self.package_id = cat.package_id
            self.update_buttons()
        except Exception as error:
            self.header, self.rows, self.package_id = [], [], None
            self.copy_button.setEnabled(False)
            self.export_button.setEnabled(False)
            self.view.model.setRowCount(0)
            self.view.rows = []
            self.subtitle.setText(str(error))
            self.studio.say(f"{APP}: {error}")

    def names(self) -> list[str]:
        cat = self.studio.catalogue
        if cat is None:
            return []
        return (
            [r.name for r in cat.records]
            if _get(self.scope.currentIndex) == 0
            else list(self.selection)
        )

    def _replace_table(self, columns: list[str]) -> None:
        """GlyphTable columns are fixed, so a new master list gets a new table."""
        if self.view is not None and list(self.view.columns) == list(columns):
            return
        old = self.view
        self.view = fontui.glyph_table(list(columns), self.widget)
        set_help(
            self.view.view,
            "Glyph table",
            "Compare advance widths in font units across masters, plus contours and components on the current master. "
            "Choose a glyph to preview it.",
            label=self.subtitle,
        )
        self.view.row_selected.connect(self.row_chosen)
        self.view.filter_box.textChanged.connect(lambda *_: self.update_buttons())
        self.layout.insertWidget(
            self.layout.indexOf(old.widget) if old is not None else 2,
            self.studio.shell.embed(self.view),
            1,
        )
        if old is not None:
            old.widget.hide()
            old.close()

    def update_buttons(self) -> None:
        """Export needs rows and a file; Copy needs rows (the original rule)."""
        path = _get(self.path.text).strip()
        ready = bool(self.rows) and bool(self.view.proxy.rowCount())
        self.export_button.setEnabled(ready and bool(path))
        self.copy_button.setEnabled(ready)
        if not path and self.studio.catalogue is not None:
            self.studio.say(model.CSV_HINT)

    def row_chosen(self, name: str, *args: Any) -> None:
        self.studio.show_glyphs([name])

    def choose(self) -> None:
        """Non-modal save dialog; the chosen path lands in the File field."""
        if self.chooser is not None:
            self.chooser.close()
        self.chooser = QtGui.QFileDialog(
            self.widget,
            model.CSV_TITLE,
            _get(self.path.text) or model.CSV_DEFAULT,
            model.CSV_FILTER,
        )
        self.chooser.setAcceptMode(QtGui.QFileDialog.AcceptSave)
        self.chooser.setDefaultSuffix("csv")
        self.chooser.fileSelected.connect(lambda path, *args: self.path.setText(path))
        self.chooser.open()

    def output_rows(self) -> list:
        """Refuse an obsolete font or selection, even if the table still has rows."""
        cat = self.current_report()
        if _get(self.scope.currentIndex) == 1:
            names = self.studio.selection()
            self.studio.check(self.package_id)
        else:
            names = [record.name for record in cat.records]
        if model.table(cat, names) != (self.header, self.rows):
            raise ValueError("Glyphs or selection changed. Refresh the glyph table.")
        rows = [self.rows[i] for i in _visible(self.view)]
        if not rows:
            raise ValueError("No visible rows to export.")
        return rows

    def copy(self) -> None:
        """Copy the visible CSV snapshot to the clipboard."""
        rows = self.output_rows()
        self.clipboard(model.to_csv(self.header, rows))
        self.studio.say(f"Copied {len(rows)} rows")

    def export(self, path: Any = None) -> Any:
        """Write the visible snapshot to the chosen UTF-8 (BOM) CSV file."""
        path = path or _get(self.path.text).strip()
        if not path or not self.rows:
            raise ValueError(model.CSV_HINT)
        rows = self.output_rows()
        size = model.write_csv(path, self.header, rows)
        self.last_result = {"path": path, "rows": len(rows), "bytes": size}
        self.studio.say(f"Wrote {len(rows)} rows to {pathlib.Path(path).name}")
        return path


class UnicodeTab(Tab):
    """Unicode Coverage: blocks the font touches, coverage and selection of a block's glyphs."""

    def __init__(self, studio: Studio) -> None:
        super().__init__(studio)
        self.show_all = _check(
            self.widget,
            self.layout,
            "Show empty blocks",
            False,
            lambda: self.run(self.rescan),
            help="Include Unicode blocks with no characters encoded in this font.",
        )
        self.view = self.table(
            ["Block", "Range", "Coverage", "Characters"], self.row_chosen
        )
        set_help(
            self.view.view,
            "Unicode blocks",
            "Compare the font’s code points with the assigned characters in each block. "
            "Choose a row to preview its glyphs. Double-click to select them.",
            label=self.subtitle,
        )
        buttons = QtGui.QHBoxLayout()
        self.layout.addLayout(buttons)
        self.select_button = _button(
            self.widget,
            buttons,
            "Select block",
            lambda: self.run(self.select_block),
            help="Replaces the Font window selection with glyphs in the chosen block. "
            "For a shared code point, only the first glyph is used.",
        )
        self.view.view.doubleClicked.connect(
            lambda index: self.run(
                lambda: self.select_block(self.view.proxy.mapToSource(index).row())
            )
        )
        self.view.filter_box.textChanged.connect(lambda *_: self.progress())
        self.case = CaseTab(studio)
        buttons.addStretch(1)
        buttons.addWidget(self.case.widget)
        self.codes: dict[int, str] = {}
        self.rows: list[tuple] = []
        self.outside: list[int] = []
        self.current = -1
        self.package_id: Any = None

    def refresh(self) -> None:
        cat = self.studio.catalogue
        self.package_id, self.codes, self.rows, self.outside, self.current = (
            None,
            {},
            [],
            [],
            -1,
        )
        self.view.set_rows([])
        if cat is None:
            self.subtitle.setText(NO_FONT)
            return
        self.codes = model.font_codes(cat)
        self.rows, self.outside = model.coverage(
            list(self.codes), bool(_get(self.show_all.isChecked))
        )
        self.subtitle.setText(model.coverage_subtitle(self.codes, self.rows))
        self.view.set_rows(
            [
                _row(
                    name,
                    None,
                    (
                        f"{start:04X}–{end:04X}",
                        model.percent(covered, total),
                        f"{covered} / {total}",
                    ),
                )
                for start, end, name, covered, total in self.rows
            ]
        )
        self.progress()
        self.studio.say(model.coverage_status(self.rows, self.outside))
        self.package_id = cat.package_id

    def progress(self) -> None:
        """Install bars on visible proxy rows, including newly unfiltered blocks."""
        for i, (_, _, name, covered, total) in enumerate(self.rows):
            index = self.view.proxy.mapFromSource(self.view.model.index(i, 2))
            if not index.isValid() or self.view.view.indexWidget(index) is not None:
                continue
            bar = QtGui.QProgressBar(self.view.view)
            bar.setRange(0, max(1, total))
            bar.setValue(min(covered, max(1, total)))
            bar.setFormat(model.percent(covered, total))
            bar.setMaximumHeight(16)
            set_help(
                bar,
                name,
                f"{covered} code points covered out of {total} assigned characters.",
            )
            self.view.view.setIndexWidget(index, bar)

    def row_chosen(self, name: str, *args: Any) -> None:
        names = [r[2] for r in self.rows]
        self.current = names.index(name) if name in names else -1
        if self.current >= 0:
            start, end = self.rows[self.current][:2]
            self.studio.show_glyphs(model.block_names(self.codes, start, end))

    def select_block(self, row: int | None = None) -> list[str] | None:
        """Select encoded glyphs in the requested block of the scanned font."""
        cat = self.current_report()
        if model.font_codes(cat) != self.codes:
            raise ValueError("Encodings changed. Refresh the report.")
        row = self.current if row is None else row
        if row not in _visible(self.view):
            return None
        start, end, name = self.rows[row][:3]
        selected = self.studio.select(
            model.block_names(self.codes, start, end), self.package_id
        )
        self.studio.say(
            f"{name}: selected {len(selected)} glyph{model.plural(len(selected))}"
        )
        return selected


class EmptyTab(Tab):
    """Empty Glyphs: glyphs without contours on some or all masters."""

    def __init__(self, studio: Studio) -> None:
        super().__init__(studio)
        self.skip = _check(
            self.widget,
            self.layout,
            model.HIDE_SPACES,
            True,
            lambda: self.run(self.rescan),
            help="Omit spaces, control characters and glyphs often left empty on purpose, including .notdef.",
        )
        self.view: Any = None
        self.view = self.table(["Glyph"], self.row_chosen)
        self.help_table()
        buttons = QtGui.QHBoxLayout()
        self.layout.addLayout(buttons)
        self.select_button = _button(
            self.widget,
            buttons,
            SELECT,
            lambda: self.run(self.select_rows),
            help="Replaces the Font window selection with the chosen glyphs. Double-click to select one. "
            "With no row chosen, it selects all visible results.",
        )
        self.rows: list[tuple[str, list[str]]] = []
        self.masters: tuple[str, ...] = ()
        self.package_id: Any = None

    def help_table(self) -> None:
        self.view.view.setSelectionMode(QtGui.QAbstractItemView.ExtendedSelection)
        self.view.view.doubleClicked.connect(
            lambda index: self.run(
                lambda: self.select_rows([self.view.proxy.mapToSource(index).row()])
            )
        )
        set_help(
            self.view.view,
            "Empty glyphs",
            "Choose a glyph to preview it. A master counts as empty if its layer is missing "
            "or has no contours, even if it has components.",
            label=self.subtitle,
        )

    def refresh(self) -> None:
        cat = self.studio.catalogue
        self.package_id, self.rows = None, []
        self.select_button.setEnabled(False)
        if cat is None:
            self.subtitle.setText(NO_FONT)
            self.view.set_rows([])
            return
        self.masters = cat.masters
        self.rows = model.scan_empty(cat, bool(_get(self.skip.isChecked)))
        columns = ["Glyph", *self.masters]
        if list(self.view.columns) != columns:
            old = self.view
            self.view = fontui.glyph_table(columns, self.widget)
            self.help_table()
            self.view.row_selected.connect(self.row_chosen)
            self.layout.insertWidget(
                self.layout.indexOf(old.widget), self.studio.shell.embed(self.view), 1
            )
            old.widget.hide()
            old.close()
        self.view.set_rows(
            [
                _row(
                    name,
                    None,
                    tuple("empty" if m in empty else "✓" for m in self.masters),
                )
                for name, empty in self.rows
            ]
        )
        self.subtitle.setText(model.empty_subtitle(self.rows, self.masters))
        self.studio.say(
            f"Choose a glyph to preview it. With no row chosen, {SELECT} selects all results."
            if self.rows
            else ""
        )
        self.select_button.setEnabled(bool(self.rows))
        self.package_id = cat.package_id

    def row_chosen(self, name: str, *args: Any) -> None:
        self.studio.show_glyphs([name])

    def select_rows(self, rows: list[int] | None = None) -> list[str] | None:
        """Select the chosen row, or every row when none is chosen (the original rule)."""
        if self.package_id is None:
            raise ValueError("Refresh the report with an open font first.")
        cat = self.current_report()
        if (
            cat.masters != self.masters
            or model.scan_empty(cat, bool(_get(self.skip.isChecked))) != self.rows
        ):
            raise ValueError("Empty glyphs changed. Refresh the report.")
        if rows is None:
            selected = self.view.view.selectionModel().selectedRows()
            rows = sorted(
                self.view.proxy.mapToSource(index).row() for index in selected
            )
            if not rows:
                rows = _visible(self.view)
        names = [self.rows[r][0] for r in rows if 0 <= r < len(self.rows)]
        if not names:
            return None
        selected = self.studio.select(names, self.package_id)
        self.studio.say(f"Selected {len(selected)} glyph{model.plural(len(selected))}")
        return selected


class CaseTab(Tab):
    """Case Coverage and Smallcap Consistency: the original windows, opened from one tab."""

    def __init__(self, studio: Studio) -> None:
        super().__init__(studio)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.subtitle.hide()
        buttons = QtGui.QHBoxLayout()
        self.layout.addLayout(buttons)
        _button(
            self.widget,
            buttons,
            "Check case",
            lambda: self.run(self.case_coverage),
            help="Opens Case Coverage for the whole font. Find missing capitals or lowercase partners "
            "and check whether both will export.",
        )
        _button(
            self.widget,
            buttons,
            "Check small caps",
            lambda: self.run(self.smallcaps),
            help="Compares small caps across the font with capitals, lowercase glyphs and kerning groups. "
            "Opens a separate report.",
        )
        self.window: Any = None

    def refresh(self) -> None:
        pass

    def case_coverage(self) -> Any:
        """Open the original Case Coverage dialog with the launcher's GlyphData callbacks."""
        studio = self.studio
        if studio.case_metadata is None or studio.case_preferred is None:
            raise ValueError(
                "Case Coverage needs GlyphData; open Font Audit from its Scriptmix launcher."
            )
        self.window = studio.backends().case_coverage.show(
            studio.case_metadata, studio.case_preferred
        )
        return self.window

    def smallcaps(self) -> Any:
        """Capture afresh, then open or replace the owned Smallcap Consistency report."""
        backends = self.studio.backends()
        report = backends.smallcaps.current_report()
        self.window = backends.reports.show_report(
            report, title="Smallcap Consistency", key="report_smallcap_consistency"
        )
        return self.window


class UnreferencedTab(Tab):
    """Select Unreferenced Glyphs: unencoded glyphs nothing refers to, for review."""

    SUBTITLE = (
        "Unencoded glyphs not used as components, in auto recipes, in the feature code or in its "
        "classes. Many are alternates waiting for a feature: review before deleting anything."
    )

    def __init__(self, studio: Studio) -> None:
        super().__init__(studio)
        self.view = self.table(["Glyph", "Hint"], self.row_chosen)
        set_help(
            self.view.view,
            "Unreferenced glyphs",
            "Choose an unencoded glyph to preview it. Review these glyphs before deleting any, "
            "as some may be alternates for future features.",
            label=self.subtitle,
        )
        buttons = QtGui.QHBoxLayout()
        self.layout.addLayout(buttons)
        self.select_button = _button(
            self.widget,
            buttons,
            SELECT,
            lambda: self.run(self.apply),
            help="Checks the font again and replaces the Font window selection with the visible "
            "unreferenced glyphs. No glyphs are deleted.",
        )
        self.rows: list[tuple[str, str]] = []
        self.package_id: Any = None
        self.last_result: dict | None = None
        studio.shell.connect(studio.shell.tabs.currentChanged, self.load_if_current)

    def snapshot(self, package: Any) -> tuple:
        """Include the full ordered source, even if the candidates do not change."""
        backend = self.studio.backends().unreferenced
        source = backend.source_values(package)
        result = (package.master, tuple(package.masters), source)
        self.studio.check(package.id)
        return result

    def refresh(self) -> None:
        self.rows, self.package_id, self.source = [], None, None
        self.select_button.setEnabled(False)
        self.view.set_rows([])
        self.subtitle.clear()
        self.load_if_current()

    def load_if_current(self, *args: Any) -> None:
        """Scan once per refresh, only when this report is in front."""
        tabs = self.studio.shell.tabs
        index = tabs.indexOf(self.widget)
        if self.package_id is not None or index < 0 or index != _get(tabs.currentIndex):
            return
        if self.studio.catalogue is None:
            self.subtitle.setText("Open a font, then run this script again.")
            return
        try:
            package = self.studio.package()
            self.source = self.snapshot(package)
            rows = [
                tuple(row)
                for row in self.studio.backends().unreferenced.unreferenced(package)
            ]
            if self.snapshot(package) != self.source:
                raise ValueError("Unreferenced glyphs changed; refresh this tab.")
            self.rows = rows
        except ERRORS as error:
            self.subtitle.setText(str(error))
            self.studio.say(f"{APP}: {error}")
            return
        self.view.set_rows([_row(name, None, (hint,)) for name, hint in self.rows])
        self.select_button.setEnabled(bool(self.rows))
        count = len(self.rows)
        summary = (
            f"{count} unreferenced glyph{model.plural(count)}"
            if count
            else "Every glyph is encoded or referenced"
        )
        self.subtitle.setText(self.SUBTITLE if count else summary)
        self.studio.say(summary)
        self.package_id = package.id

    def row_chosen(self, name: str, *args: Any) -> None:
        self.studio.show_glyphs([name])

    def apply(self) -> list[str]:
        """Select the exact candidates only while a fresh scan still gives the same rows."""
        self.studio.check(self.package_id)
        fresh = [
            tuple(row)
            for row in self.studio.backends().unreferenced.unreferenced(
                self.studio.package()
            )
        ]
        if fresh != self.rows or self.snapshot(self.studio.package()) != self.source:
            raise ValueError("Unreferenced glyphs changed; refresh this tab.")
        names = [self.rows[i][0] for i in _visible(self.view)]
        if not names:
            raise ValueError("No visible unreferenced glyphs.")
        selected = self.studio.select(names, self.package_id)
        self.last_result = {"selected": len(set(names))}
        self.studio.say(
            f"Selected {self.last_result['selected']} glyphs in the Font window for review"
        )
        return selected


TAB_CLASSES = {
    "Overview": OverviewTab,
    "Glyph table": GlyphTableTab,
    "Coverage": UnicodeTab,
    "Empty": EmptyTab,
    "Unreferenced": UnreferencedTab,
}

__all__ = [
    "TAB_CLASSES",
    "CaseTab",
    "EmptyTab",
    "GlyphTableTab",
    "OverviewTab",
    "Tab",
    "UnicodeTab",
    "UnreferencedTab",
]
