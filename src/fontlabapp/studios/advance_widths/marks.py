# this_file: src/fontlabapp/studios/advance_widths/marks.py
# SPDX-License-Identifier: Apache-2.0
"""Marks tab: Zero-Width Marks as a dry run, then one Undo step.

Sets the advance of the selected combining marks to 0 and keeps the
outline, hangs it left by the old width, or centres its ink on the origin.
"Only combining marks (Mn, Me, or name ending in comb)" is on by default.
Apply writes one ``Advance Widths: zero mark widths …`` Undo step.
"""

from typing import Any

from .._kerning_ui import check, combo, get, row
from . import widths
from ._layers import LayerPanel, check_source

ONLY_MARKS = "Only combining marks (Mn, Me, or name ending in comb)"


class MarksPanel(LayerPanel):
    """Zero-Width Marks."""

    MODES = (("zero", "zero mark widths", ("Width", "New width", "Outline shift")),)

    def build_controls(self, form: Any) -> None:
        self.only_marks = check(
            self.widget,
            form,
            ONLY_MARKS,
            True,
            self.contain(self.refresh),
            "Skips selected glyphs that are not combining marks, so letters and spacing "
            "accents keep their width.",
        )
        self.placement = row(
            self.widget,
            self.targets,
            "Outline",
            combo(
                self.widget,
                [t for t, _ in widths.PLACEMENTS],
                self.contain(self.refresh),
            ),
            "What happens to the drawing when the width becomes zero: it stays where it "
            "is, moves left by the old width, or is centred on the zero point.",
        )

    def reload_view(self) -> None:
        """Only Refresh adopts a new selection. Editing the options keeps the same names."""
        self.names = []

        def capture() -> None:
            if self.tool.package is not None:
                self.tool.shell.package()
                self.names = self.tool.selected_names()
            self.refresh()

        self.contain(capture)()

    def target_glyphs(self) -> list[Any]:
        check_source(self.tool)
        glyphs = widths.find_glyphs(self.tool.package, self.names)
        if len(glyphs) != len(self.names):
            raise ValueError("A captured glyph is missing. Press Refresh.")
        if get(self.only_marks.isChecked):
            glyphs = [
                g
                for g in glyphs
                if widths.is_mark(g, widths.glyph_unicodes(self.tool.package, g))
            ]
        return glyphs

    def apply(self) -> bool:
        """Recheck links, auto layers, component bases and mark eligibility before writing."""
        if not self.ready():
            return False

        def checked() -> bool:
            _, work, dependants = self._survey(self.target_glyphs())
            check_source(self.tool)
            if widths.fingerprint(work) != self.shown or dependants != self.dependants:
                raise ValueError("Mark targets changed. Press Refresh.")
            return super(MarksPanel, self).apply()

        return bool(self.contain(checked)())

    def empty_message(self) -> str:
        if getattr(self, "names", None) and get(self.only_marks.isChecked):
            return "The selection has no combining marks. Select marks, or clear the filter."
        return super().empty_message()

    def planner(self, glyphs: list[Any], masters: list[str]) -> Any:
        return widths.zero_planner(
            widths.PLACEMENTS[get(self.placement.currentIndex)][1]
        )

    def hint(self) -> str:
        count = len({e.glyph.name for e in self.entries})
        return f"Sets the advance of {count} mark{'s' if count != 1 else ''} to 0."


__all__ = ["ONLY_MARKS", "MarksPanel"]
