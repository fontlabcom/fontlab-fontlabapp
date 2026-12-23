# this_file: src/fontlabapp/studios/kerning_proof/pairs.py
# SPDX-License-Identifier: Apache-2.0
"""Ticked text pairs retain original Set/Add, master scope and explicit-write policy."""

from typing import Any

from PythonQt import QtCore, QtGui

import fontlabapp.fontui as fontui
from fontlabapp.core.scripting import kerning_selection_api
from fontlabapp.qt.help import set_help

from fontlabapp.studios._kerning_ui import (
    BarText,
    Panel,
    bar_button,
    combo,
    get,
    line_edit,
    row,
    spin,
)


selection = kerning_selection_api()
TITLE = "Kerning Pairs from Text"


def write_kerning(package: Any, edits: dict) -> None:
    """Retain the original console writer and Undo title."""
    fontui.write_kerning(package, edits, TITLE)


class PairsPanel(Panel):
    """Read effective values, then stage only checked explicit glyph pairs."""

    BAR_STATUS = True

    def own_text(self) -> str:
        return self.count_label.text()

    def __init__(self, tool: Any, text: str = "") -> None:
        super().__init__(tool)
        inputs = self.page.inputs
        self.text = row(
            self.widget,
            inputs,
            "Text",
            line_edit(self.widget, text, "Words or glyph names such as /A/V"),
            "Starts with up to 60 selected glyphs. Lists each neighbouring pair once per text, skipping unknown glyphs and word breaks. "
            "Use Refresh after typing to list and tick all pairs.",
        )
        line = QtGui.QHBoxLayout()
        self.layout.addLayout(line)
        self.mode = row(
            self.widget,
            line,
            "Action",
            combo(self.widget, ["Set to", "Add to current"]),
            "Set gives every ticked pair the same value. Add adjusts each master's "
            "current value, including any kerning from classes.",
        )
        self.value = row(
            self.widget,
            line,
            "Units",
            spin(self.widget, -2000, 2000, 0),
            "Kerning or adjustment in font units. Negative values bring glyphs closer. "
            "Setting zero overrides class kerning for the ticked pairs.",
        )
        self.scope = row(
            self.widget,
            inputs,
            "Masters",
            combo(self.widget, [f"Current master ({tool.current})", "All masters"]),
            "Applies the ticked pairs to the master active when you opened this window "
            "or to every master. The table always shows all masters.",
        )
        inputs.addStretch(1)
        line.addStretch(1)
        self.grid = self.table(["Pair", *tool.masters], self.row_chosen)
        self.grid.proxy.setSortRole(QtCore.Qt.UserRole)
        self.fit_pairs = True
        set_help(
            self.grid.filter_box,
            "Filter",
            "Find pairs by glyph name or value. Only visible ticked pairs change.",
        )
        set_help(
            self.grid.view,
            "Glyph pairs",
            "Select a row to see the pair in the current master. Tick the pairs to change. "
            "Apply writes glyph pairs in one Undo step, overriding any class values shown.",
        )
        self.snapshot: Any = None
        self.accepted: Any = None
        self.values: dict = {}
        self.pairs: list = []
        self.source_text = ""
        self.filling = False
        self.count_label = BarText(self)
        discard = bar_button(
            self.widget,
            "Discard preview",
            self.discard,
            "Cancels the preview and ticks all pairs from the text again. The font stays unchanged.",
        )
        for signal in (
            self.grid.model.itemChanged,
            self.grid.filter_box.textChanged,
            self.text.textChanged,
            self.mode.currentIndexChanged,
            self.value.valueChanged,
            self.scope.currentIndexChanged,
        ):
            tool.shell.connect(signal, lambda *args: self.run(self.count))
        tool.shell.set_actions(
            self.widget,
            refresh=self.refresh,
            preview=self.preview_changes,
            apply=self.apply,
            ready=self.ready,
            dirty=lambda: self.accepted is not None,
            more=[(discard, lambda: self.accepted is not None)],
        )
        self.reload_view()

    def clear(self) -> None:
        self.snapshot, self.accepted, self.values, self.pairs = None, None, {}, []
        self.grid.set_rows([])
        self.subtitle.setText("Press Refresh to list the pairs.")

    def refresh(self, keep_ticks: list | None = None) -> None:
        self.clear()
        package = self.tool.shell.package()
        if package is None:
            self.subtitle.setText("Open a font first.")
            self.count()
            return
        before = fontui.kerning_snapshot(package)
        if before.masters != tuple(self.tool.masters):
            raise ValueError(
                "The masters changed. Reopen this tool to rebuild the columns."
            )
        self.source_text = get(self.text.text)
        pairs = selection.adjacent_pairs(
            selection.parse_words(self.source_text, package)
        )
        values = selection.text_values(package, self.tool.masters, pairs)
        if fontui.kerning_snapshot(package) != before:
            raise ValueError("Kerning changed while reading text pairs; refresh again.")
        rows = []
        for pair in pairs:
            cells = [
                (f"{value:g}" if own else f"{value:g}  class" if value else "–")
                for master in self.tool.masters
                for value, own in (values[pair, master],)
            ]
            rows.append(("  ".join(pair), self.tool.current, tuple(cells)))
        self.filling = True
        self.grid.set_rows(rows)
        for index in range(len(pairs)):
            item = self.grid.model.item(index, 0)
            item.setCheckable(True)
            item.setCheckState(
                QtCore.Qt.Checked
                if keep_ticks is None or pairs[index] in keep_ticks
                else QtCore.Qt.Unchecked
            )
            item.setData("  ".join(pairs[index]), QtCore.Qt.UserRole)
            for column, master in enumerate(self.tool.masters, 1):
                self.grid.model.item(index, column).setData(
                    values[pairs[index], master][0], QtCore.Qt.UserRole
                )
        self.filling = False
        if self.fit_pairs and pairs:
            # GlyphTable measures before the tick boxes are added.
            self.grid.view.resizeColumnToContents(0)
            self.fit_pairs = False
        self.subtitle.setText(
            ""
            if pairs
            else "Type at least two adjacent glyphs, then press Refresh."
        )
        self.snapshot, self.pairs, self.values = before, pairs, values
        self.count()

    def ticked(self, *, visible_only: bool = True) -> list:
        return [
            pair
            for index, pair in enumerate(self.pairs)
            if self.grid.model.item(index, 0).checkState() == QtCore.Qt.Checked
            and (
                not visible_only
                or self.grid.proxy.mapFromSource(
                    self.grid.model.index(index, 0)
                ).isValid()
            )
        ]

    def count(self) -> None:
        if self.filling:
            return
        edits = self.plan()
        cells = sum(len(pairs) for pairs in edits.values())
        self.count_label.setText(
            f"Pairs ticked  {len(self.ticked())} of {self.grid.proxy.rowCount()} · Values to set  {cells}"
            " · Apply overrides class kerning"
            if self.pairs
            else self.subtitle.text()
        )
        self.update_footer()

    def plan(self) -> dict:
        masters = self.tool.scope(get(self.scope.currentIndex) == 1)
        return selection.text_plan(
            masters,
            self.ticked(),
            self.values,
            "add" if get(self.mode.currentIndex) else "set",
            get(self.value.value),
        )

    def preview_changes(self) -> None:
        self.accepted = None
        if get(self.text.text) != self.source_text:
            self.refresh()
        if self.tool.preview is not None:
            self.tool.preview.set_layer(self.tool.current)
            self.tool.preview.set_text(self.source_text)
        self.accepted = self.plan() if self.snapshot is not None else None
        count = sum(len(pairs) for pairs in (self.accepted or {}).values())
        self.tool.say(
            f"Kerning values ready to apply  {count}"
            if count
            else "Tick at least one pair to change its kerning."
        )

    def ready(self) -> bool:
        return (
            bool(self.accepted)
            and get(self.text.text) == self.source_text
            and self.plan() == self.accepted
        )

    def apply(self) -> bool:
        if not self.ready():
            raise ValueError("Use Preview Changes before applying the ticked pairs.")
        edits, self.accepted = self.accepted, None
        try:
            result = self.tool.write(
                "Set text pairs", "on " + ", ".join(edits), edits, self.snapshot
            )
        except Exception:
            self.clear()
            raise
        try:
            if self.tool.preview is not None:
                self.tool.preview.refresh()
            keep_ticks = self.ticked(visible_only=False)
            self.refresh(keep_ticks)
        except Exception as error:
            self.clear()
            outcome = "Kerning was applied" if result else "Kerning unchanged"
            guidance = "Use Undo and Refresh." if result else "Use Refresh."
            raise RuntimeError(
                f"{outcome}; preview failed: {error}. {guidance}"
            ) from error
        self.tool.say(
            f"Kerning values set  {sum(len(pairs) for pairs in edits.values())}"
            if result
            else "No values changed."
        )
        return result

    def failed(self, error: BaseException) -> None:
        self.clear()
        self.error = f"Kerning Proof: {error}. Use Refresh."
        self.subtitle.setText(self.error)
        self.tool.say(self.error)

    def discard(self) -> None:
        self.accepted = None
        self.reload_view()

    def row_chosen(self, text: str, master: Any) -> None:
        left, right = text.split("  ", 1)
        self.tool.show_pair(left, right, master)
