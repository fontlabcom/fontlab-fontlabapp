# this_file: src/fontlabapp/studios/shape_generators/medial.py
# SPDX-License-Identifier: Apache-2.0
"""Myanmar medial-ra controls hosted with the unchanged all-master model."""

from types import SimpleNamespace
from typing import Any

from .._kerning_ui import button, get, row, spin
from ..derived_glyphs._shared import CopiesPanel
from . import myanmar


class MedialPanel(CopiesPanel):
    """Keep default U+103C resolution, width groups and whole-target refusals."""

    HEADERS = ("Template", "New glyph", "Extensions", "Bounds / action")
    TABLE_HELP = (
        "Select a row to see the template. Extensions and bounds include each master, "
        "in font units. Each new glyph takes one Undo step, plus one step for all outlines."
    )
    SELECTION = False
    UNDO = "create Myanmar medial-ra variants"

    def __init__(self, tool: Any) -> None:
        self.source_type = myanmar.panel_type()
        super().__init__(tool)

    def build_controls(self, form: Any) -> None:
        self.group_count = spin(self.widget, 1, 5, 5, slot=self.contain(self.refresh))
        row(
            self.widget,
            form,
            "Width groups",
            self.group_count,
            "Groups Myanmar consonants by advance width in the current master. "
            "Fits a medial ra to each group in every master.",
        )

    def add_buttons(self, footer: Any) -> None:
        button(
            self.widget,
            footer,
            "Use selection",
            self.contain(self.reselect),
            "Uses one selected five-contour glyph as the medial ra template. "
            "With no selection, uses the glyph for U+103C.",
        )

    def survey(self, package: Any, facts: Any, allow_rebuild: bool) -> list[Any]:
        self.live()
        if self.names is None:
            self.names = self.tool.selected_names()
        state = SimpleNamespace(
            names=self.names or [],
            group_count=SimpleNamespace(value=get(self.group_count.value)),
        )
        return self.source_type.survey(state, package, facts, allow_rebuild)

    def jobs(self, rows: list[Any]) -> list[Any]:
        return myanmar.prepare(rows)

    def plan_key(self, package: Any, rows: list[Any]) -> Any:
        return (
            package.id, get(self.group_count.value), myanmar.preview_key(rows),
            super().plan_key(package, rows),
        )

    def cells(self, record: Any) -> tuple:
        values = self.source_type.cells(SimpleNamespace(font_package=self.live), record)
        return record.source, self.tool.current, tuple(values)
