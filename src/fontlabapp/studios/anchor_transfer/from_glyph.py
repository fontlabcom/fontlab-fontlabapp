# this_file: src/fontlabapp/studios/anchor_transfer/from_glyph.py
# SPDX-License-Identifier: Apache-2.0
"""From glyph tab: Copy Anchors From Glyph as a dry run, then one Undo step.

Copies the anchors of a named source glyph into the selected glyphs, master
by master: "Add and move" or "Replace all anchors", x scaled by the advance-width ratio (on by default;
both coordinates are rounded as the original reads them, then x becomes
``round(x * ratio)``), on the current master or all masters.
The source glyph itself and layers that one side lacks are skipped. Apply
writes one ``Anchor Transfer: copy anchors <subject>`` Undo step.
"""

from typing import Any

from PythonQt import QtGui

from .._kerning_ui import check, combo, get, line_edit, row
from . import transfer
from ._panel import SCALE_HELP, AnchorPanel


class FromGlyphPanel(AnchorPanel):
    """Copy Anchors From Glyph."""

    ACTION = "Copy"
    APPLY_HELP = (
        "Copies anchors from the source into the selected glyphs in the chosen masters as one Undo step. "
        "Replace all anchors also removes anchors missing from the source. Automatic layers are skipped."
    )
    UNDO = "copy anchors"

    def build_controls(self, form: Any) -> None:
        refresh = self.contain(self.refresh)
        source = QtGui.QHBoxLayout()
        form.addLayout(source)
        self.source = row(
            self.widget,
            source,
            "Source glyph",
            line_edit(self.widget, "", "e.g. n", refresh),
            help="Type the name of the glyph whose anchors you want to copy. "
            "The source stays unchanged even if selected.",
        )
        self.scope = self.scope_box(source)
        options = QtGui.QHBoxLayout()
        form.addLayout(options)
        self.mode = row(
            self.widget,
            options,
            "Mode",
            combo(self.widget, list(transfer.MODES), refresh),
            help="Add and move keeps extra anchors in the selected glyphs. "
            "Replace all anchors removes any that the source lacks.",
        )
        self.scale = check(
            self.widget, options, transfer.SCALE_LABEL, True, refresh, help=SCALE_HELP
        )

    def source_name(self) -> str:
        return str(get(self.source.text)).strip()

    def source_glyph(self) -> Any:
        name = self.source_name()
        return (
            self.tool.package.findName(name)
            if self.tool.package is not None and name
            else None
        )

    def masters(self) -> list[str]:
        return self.tool.scope(get(self.scope.currentIndex) == 1)

    def empty_message(self) -> str:
        return "Select the glyphs to receive anchors, then press Refresh."

    def plan(self) -> transfer.Dry | None:
        self.fill_scope(self.scope)
        if self.tool.package is not None and not self.source_name():
            self.glyphs = self.target_glyphs()
            self.subtitle.setText(
                f"Type the source glyph name to copy anchors to {super().intro()}."
                if self.glyphs
                else self.empty_message()
            )
            return None
        return super().plan()

    def planner(self, glyphs: list[Any], masters: list[str]) -> Any:
        source = self.source_glyph()
        if source is None:
            raise ValueError(f"No glyph named “{self.source_name()}”")
        return transfer.copy_planner(
            source, bool(get(self.scale.isChecked)), get(self.mode.currentIndex) == 1
        )

    def intro(self) -> str:
        return f"Anchors go to {super().intro()}"

    def summary(self) -> str:
        count = self.dry.anchors
        return f"{count} anchor change{'s' if count != 1 else ''} from {self.source_name()}"


__all__ = ["FromGlyphPanel"]
