# this_file: src/fontlabapp/studios/kerning_proof/tabs.py
# SPDX-License-Identifier: Apache-2.0
"""Read-only text preview and staged original symmetry with complete diagnostics."""

from typing import Any

from PythonQt import QtGui

from fontlabapp.core.scripting import current_package, kerning_layout
from fontlabapp.qt.help import set_help
from fontlabapp.studios._kerning import side_name
from fontlabapp.studios._kerning_ui import (
    Panel,
    bar_button,
    check,
    combo,
    get,
    line_edit,
    row,
    spin,
)

from .stage import SymmetryStage
from .text import Canvas, outline, parse_text


class TextPanel(Panel):
    """Control the captured TMetrics without allowing edits through its preview."""

    BAR_STATUS = True

    def __init__(self, tool: Any, text: str = "") -> None:
        super().__init__(tool)
        inputs = self.page.inputs
        self.text = row(
            self.widget,
            inputs,
            "Text",
            line_edit(self.widget, text, "Text or glyph names such as /Aacute/V"),
            "Starts with up to 60 selected glyphs in the chosen master. Mix letters and slash-prefixed "
            "glyph names. Missing glyphs are skipped.",
        )
        line = QtGui.QHBoxLayout()
        self.layout.addLayout(line)
        self.master = row(
            self.widget,
            inputs,
            "Master",
            combo(self.widget, tool.masters),
            "Shows outlines and kerning from this master in the proof. "
            "The font's current master stays the same.",
        )
        if tool.current in tool.masters:
            self.master.setCurrentIndex(tool.masters.index(tool.current))
        inputs.addStretch(1)
        self.size = row(
            self.widget,
            line,
            "Size",
            spin(self.widget, 16, 240, 72, suffix=" px"),
            "Sets the proof size in pixels per em. The outlines shrink to fit long lines.",
        )
        self.kerned = check(
            self.widget,
            line,
            "Kerning",
            True,
            help="Shows the text with kerning from this master. Turn it off to judge spacing alone.",
        )
        self.show_values = check(
            self.widget,
            line,
            "Show values",
            True,
            help="Shows nonzero kerning in font units under the outlines when Kerning is on.",
        )
        self.rows, self.paths = [], {}
        self.upm, self.ascender, self.descender = 1000, 800, -200
        self.canvas = Canvas(self)
        self.layout.insertWidget(0, self.canvas, 1)
        set_help(
            self.canvas,
            "Outline proof",
            "Shows the chosen master's glyph outlines and pair spacing. "
            "The upper preview only supports kerning in the font's current master.",
        )
        tool.shell.set_actions(self.widget, refresh=self.refresh, primary="refresh")
        for signal in (
            self.text.textChanged,
            self.master.currentIndexChanged,
            self.size.valueChanged,
            self.kerned.toggled,
        ):
            tool.shell.connect(signal, lambda *args: self.run(self.refresh))
        tool.shell.connect(self.show_values.toggled, lambda *args: self.canvas.update())
        if text:
            self.run(self.refresh)

    def ensure_target(self) -> None:
        package = self.tool.package
        if package is not None and current_package(package.id) is None:
            raise ValueError(
                "The original font is no longer current. Reopen this tool."
            )

    def clear(self) -> None:
        self.rows, self.paths = [], {}
        self.canvas.update()

    def refresh(self, *, update_preview: bool = True) -> None:
        self.clear()
        self.ensure_target()
        package = self.tool.package
        if package is not None:
            self.upm = package.upm
            self.ascender, self.descender = (
                package.ascender_value,
                package.descender_value,
            )
            master = get(self.master.currentText)
            rows = kerning_layout(
                package,
                parse_text(get(self.text.text), package),
                master,
                self.kerned.isChecked(),
            )
            paths = {
                name: outline(package.findName(name).findLayer(master))
                for name, *_ in rows
            }
            self.ensure_target()
            self.rows, self.paths = rows, paths
            kerned = [row for row in rows if row[3]]
            self.subtitle.setText(
                f"{master} master · glyph outlines with {'kerning applied' if self.kerned.isChecked() else 'kerning off'}"
            )
            self.tool.say(
                f"Glyphs  {len(rows)} · Kerned gaps  {len(kerned)} · Total  {sum(row[3] for row in kerned):g} units"
            )
        else:
            self.subtitle.setText("Open a font first.")
        self.canvas.update()
        preview = self.tool.preview
        if preview is not None and update_preview:
            preview.set_layer(get(self.master.currentText))
            preview.set_text(get(self.text.text))
            preview.set_view(size=get(self.size.value), kerning=self.kerned.isChecked())
            preview.refresh()


def _before(item: dict) -> str:
    return " / ".join(
        "–" if value is None else f"{value:g}" for value in item["before"]
    )


def _details(report: dict) -> str:
    """Keep the original comparison order, including repeated uses of the same class."""
    lines = [
        report["result"],
        "A new value of zero removes both pairs. Matching zeros stay.",
        "Glyphs checked  " + " ".join(report["targets"]),
    ]
    if report["skipped_masters"]:
        lines.append("Skipped masters  " + ", ".join(report["skipped_masters"]))
    for master in report["masters"]:
        lines.append(
            f"\n{master['master']} · Comparisons  {master['comparisons']} · "
            f"Differences  {master['mismatch_count']} · Pair changes  {master['net_changed_keys']}"
        )
        for choice in master["class_ambiguities"]:
            side = "left" if choice["side"] == "KernLeft" else "right"
            classes = ", ".join(choice["competing_classes_in_native_order"])
            lines.append(
                f"{choice['glyph']} on the {side} uses the first class of {classes}."
            )
        for item in master["mismatches"]:
            pairs = [
                " ".join(
                    side_name(tuple(side)) if isinstance(side, list) else side
                    for side in item[direction]
                )
                for direction in ("forward", "reverse")
            ]
            value = item["requested_value"]
            result = f"{value:g}" if value else "delete both"
            lines.append(
                f"{' '.join(item['glyph_pair'])} · {' / '.join(pairs)} · {_before(item)} → {result}"
            )
    return "\n".join(lines)


class SymmetryPanel(Panel):
    """All original configured targets, class choices, warnings and master counts."""

    BAR_STATUS = True

    def __init__(self, tool: Any) -> None:
        super().__init__(tool)
        self.stage = SymmetryStage(tool.shell.package)
        self.table = self.table(
            ["Pair", "Master", "Before", "New", "Warning"], self.row_chosen
        )
        set_help(
            self.table.filter_box,
            "Filter",
            "Find pairs by glyph name, master or value. Clear the filter before applying symmetry.",
        )
        set_help(
            self.table.view,
            "Symmetry",
            "Compare kerning in both directions in font units. A dash marks a missing direction. "
            "Select a pair to preview it, but Apply Symmetry affects every listed pair, including classes.",
        )
        self.details = QtGui.QPlainTextEdit(self.widget)
        self.details.setReadOnly(True)
        self.details.hide()
        self.details.setAccessibleName("Symmetry report")
        self.layout.addWidget(self.details, 1)
        set_help(
            self.details,
            "Symmetry report",
            "Shows each comparison that differs, in the order checked. "
            "Class names start with an at sign. Later comparisons can change the same class pair again.",
        )
        self.subtitle.setText(
            "Preview Changes compares kerning in both orders, such as AV and VA, "
            "for a fixed set of letters, small caps, digits and punctuation. "
            "Masters with # or Ctr in their names are skipped."
        )
        discard = bar_button(
            self.widget,
            "Discard preview",
            self.contain(self.discard_preview),
            "Clears the symmetry report and cancels all proposed changes without editing the font.",
        )
        tool.shell.set_actions(
            self.widget,
            refresh=self.refresh,
            preview=self.preview_changes,
            apply=self.apply,
            ready=self.ready,
            dirty=self.stage.ready,
            apply_label="Apply Symmetry",
            more=[(discard, lambda: self.stage.result is not None)],
        )

        tool.shell.connect(
            self.table.filter_box.textChanged, lambda *_: self.update_footer()
        )

    def ready(self) -> bool:
        return self.stage.ready() and not get(self.table.filter_box.text)

    def refresh(self) -> None:
        self.discard()
        self.subtitle.show()

    def discard(self) -> None:
        self.stage.before, self.stage.result = None, None
        self.table.set_rows([])
        self.details.setPlainText("")
        self.details.hide()
        self.update_footer()

    def render(self, report: dict) -> None:
        self.details.setPlainText(_details(report))
        self.details.show()
        rows = [
            (
                "  ".join(item["glyph_pair"]),
                master["master"],
                (
                    master["master"],
                    _before(item),
                    item["requested_value"] or "Delete both",
                    "Missing direction" if item["warning"] else "",
                ),
            )
            for master in report["masters"]
            for item in master["mismatches"]
        ]
        self.table.set_rows(rows)
        self.tool.say(
            "Symmetry applied."
            if report["applied"]
            else f"Differences in kerning  {len(rows)} · The font is unchanged."
        )

    def preview_changes(self) -> None:
        self.discard()
        try:
            self.render(self.stage.preview())
        except Exception:
            self.discard()
            raise

    def apply(self) -> None:
        if get(self.table.filter_box.text):
            raise ValueError("Clear the filter before applying symmetry.")
        self.render(self.stage.apply())
        if self.tool.preview is not None:
            self.tool.preview.refresh()

    def row_chosen(self, text: str, master: Any) -> None:
        left, right = text.split("  ", 1)
        self.tool.show_pair(left, right, master)
