# this_file: src/fontlabapp/glyphs/identity_tools/glyph_labels/different_colours.py
# SPDX-License-Identifier: Apache-2.0
"""Choose marks or add displayed glyphs with other colours in one studio tab."""

from typing import Any

from PythonQt import QtGui

from fontlabapp import _native
from fontlabapp.core.scripting import current_package
from fontlabapp.glyphs.selection._mark_colors_native import _capture
from fontlabapp.glyphs.selection.mark_colors import plan, select_different_mark_colours
from fontlabapp.qt.help import set_help
from fontlabapp.qt.properties import value

from .select_by_mark import SelectByMark


def different(parent: Any) -> "Panel":
    """Open the original Select Different Mark Colours command."""
    return Panel(parent, other=True)


class Panel(SelectByMark):
    """The mode is part of the shell's preview, as are the chosen rows."""

    def __init__(self, parent: Any = None, *, other: bool = False) -> None:
        super().__init__(parent)
        self.mode = QtGui.QComboBox()
        self.mode.addItems(["Choose marks", "Other colours"])
        self.mode.setCurrentIndex(int(other))
        self.options.insertWidget(0, self.mode)
        set_help(
            self.mode,
            "Select by mark",
            "Choose marks from the whole font, or extend the selection with colours "
            "it does not contain. Unmarked glyphs count as a separate colour.",
        )
        self.candidates = QtGui.QPlainTextEdit()
        self.candidates.setReadOnly(True)
        self.root.addWidget(self.candidates, 1)
        set_help(
            self.candidates,
            "Other colours",
            "These glyphs have marks missing from the Font window selection. "
            "Only glyphs visible in that window will be added.",
        )
        self.before = ()
        self.package_id = None
        self._connect(self.mode.currentIndexChanged, self.switch)
        self.switch()

    def other(self) -> bool:
        return value(self.mode, "currentIndex") == 1

    def switch(self, *args: Any) -> None:
        other = self.other()
        for widget in (self.table, self.add):
            widget.setVisible(not other)
        self.candidates.setVisible(other)
        self.status.setText(
            "Adds visible glyphs with other mark colours to the selection."
            if other
            else f"{len(self.groups)} mark value{'s' if len(self.groups) != 1 else ''}"
        )
        # Revisiting a preview must not silently replace its selection.
        if other and self.package_id is None:
            if current_package() is None:
                self.candidates.setPlainText(
                    "Open a font and activate its Font window."
                )
            else:
                self.refresh()

    def proof_names(self) -> list[str]:
        """The glyphs for the preview: of the chosen rows, or the other colours."""
        if self.other():
            indices = set(plan(self.before)) if self.before else ()
            return [glyph.name for glyph in self.before if glyph.index in indices]
        return self.names_of(self.chosen_rows() or [0])

    def refresh(self) -> None:
        if not self.other():
            return self.reload()
        package = current_package()
        if package is None:
            raise ValueError("Open a font and activate its Font window.")
        self.package_id = package.id
        self.before = _capture(_native("FL").fl)
        indices = set(plan(self.before))
        names = [glyph.name for glyph in self.before if glyph.index in indices]
        if not any(glyph.selected for glyph in self.before):
            self.candidates.setPlainText(
                "Select glyphs in the Font window, then refresh."
            )
            return
        self.candidates.setPlainText(
            f"Whole-font candidates: {len(names)}. Only visible glyphs will be added.\n"
            + ", ".join(names)
            if names
            else "No glyphs have other mark colours."
        )

    def preview(self) -> None:
        if self.other():
            self.refresh()
        else:
            self.ensure_snapshot()

    def apply(self) -> tuple[str, ...] | None:
        if not self.other():
            return self.select_rows()
        if (
            current_package(self.package_id) is None
            or _capture(_native("FL").fl) != self.before
        ):
            raise ValueError(
                "Font, marks or selection changed; refresh and preview again."
            )
        count = len(plan(self.before))
        names = select_different_mark_colours()
        self.refresh()
        if count:
            added = ", ".join(names) or "No additions. Check the Font window filter."
            self.candidates.setPlainText(
                f"Whole-font candidates: {count}\nAdded ({len(names)}): {added}"
            )
        return names
