# this_file: src/fontlabapp/studios/shape_generators/panel.py
# SPDX-License-Identifier: Apache-2.0 AND MIT
"""Host the original Comb, Sandblast and Sansomatic planners in sortable tabs."""

from importlib import import_module
from types import SimpleNamespace
from typing import Any

from PythonQt import QtGui

from fontlabapp.core import linked_metrics as links
from fontlabapp.fontui import outline_generators_backends
from fontlabapp.qt.help import set_help

from .._kerning_ui import Panel, button, check, get, row, spin
from ..derived_glyphs._shared import plural
from ..transform_studio.native import snapshot

services = outline_generators_backends()
SETTINGS = {
    "comb": (("Strips", 1, 100, 7, 0), ("Filled %", 1, 99, 50, 0)),
    "sandblast": (
        ("Holes", 1, 1000, 50, 0),
        ("Radius", 0.1, 1000, 3, 1),
        ("Seed", 0, 1000000, 1, 0),
    ),
    "sansomatic": (
        ("Height", 1, 5000, 700, 0),
        ("Width", 1, 5000, 450, 0),
        ("Vertical stroke", 1, 5000, 70, 0),
        ("Horizontal stroke", 1, 5000, 55, 0),
        ("Side space", 0, 5000, 45, 0),
    ),
}
FIELD_HELP = {
    "Strips": "Replaces each closed ribbon with this many strips. "
    "The ribbon needs two straight ends and matching segments on both sides.",
    "Filled %": "Percentage of each strip left filled. "
    "At 50%, the strip and its gap are equally wide.",
    "Holes": "Maximum number of holes to cut in each closed element. "
    "Fewer may fit between edges and counters.",
    "Radius": "Maximum radius of each irregular hole in font units.",
    "Seed": "Change this number to scatter holes differently. "
    "The same outline, settings and seed give the same pattern.",
    "Height": "Cap height above the baseline in font units. "
    "Only empty layers of the selected capitals are built.",
    "Width": "Design width in font units, excluding sidebearings. "
    "The capital I uses the vertical stroke width instead.",
    "Vertical stroke": "Thickness of stems and diagonals in font units. "
    "Use less than half the design width.",
    "Horizontal stroke": "Thickness of horizontal strokes in font units. "
    "Use less than half the cap height.",
    "Side space": "Space in font units added to each side of the design width to set the advance.",
}


def _strips_change_extent(edits: list) -> bool:
    for _, contour, strips, _ in edits:
        old = [node.x for node in contour.nodes()]
        new = [point[0] for strip in strips for point in strip]
        if (min(old), max(old)) != (min(new), max(new)):
            return True
    return False


class GeneratorPanel(Panel):
    """Require an accepted plan over captured glyphs, masters and geometry."""

    def __init__(self, tool: Any, mode: str) -> None:
        super().__init__(tool)
        self.mode = mode
        self.model = import_module(f"{__package__}.{mode}")
        self.source_type = (
            self.model.panel_type() if mode == "sansomatic" else self.model.ToolPanel
        )
        self.names: list[str] | None = None
        self.key = None
        self.controls = []
        self.accepted = None
        self.plan = None
        self.baseline = None
        self.cache = {}
        self.build_inputs()
        per_row = 2 if mode == "sansomatic" else 3
        for index, (title, low, high, value, decimals) in enumerate(SETTINGS[mode]):
            if index % per_row == 0:
                line = QtGui.QHBoxLayout()
                self.layout.addLayout(line)
            control = spin(
                self.widget,
                low,
                high,
                value,
                decimals=decimals,
                slot=self.contain(self.refresh),
            )
            control.setMaximumWidth(90 if title == "Seed" else 80)
            self.controls.append(control)
            row(self.widget, line, title, control, FIELD_HELP[title])
        options = QtGui.QHBoxLayout()
        self.layout.addLayout(options)
        self.compatible = check(
            self.widget,
            options,
            services.writer.COMPATIBLE_LABEL,
            True,
            self.contain(self.refresh),
            "Skips a glyph if structural changes would differ between masters. "
            "Use All masters to change the same contours throughout the font.",
        )
        self.bases = check(
            self.widget,
            options,
            "Edit composite bases",
            False,
            self.contain(self.refresh),
            "Also edits bases of automatic composites. Rebuilding these composites "
            "can lose anchors or locks that Undo cannot restore.",
        )
        options.addStretch(1)
        self.grid = self.table(
            ["Glyph", "Master", "Item", "Now", "After"], self.contain(self.chosen)
        )
        self.grid.layer_column = True
        set_help(
            self.grid.filter_box,
            "Filter",
            "Shows only rows containing this text. Changes still apply to hidden rows.",
        )
        set_help(
            self.grid.view,
            "Changes",
            "Compare the outlines before and after the change, or see why a layer "
            "will be skipped. Select a row to see its glyph in that master.",
        )
        self.discard_button = QtGui.QPushButton("Discard preview", self.widget)
        set_help(
            self.discard_button,
            "Discard preview",
            "Reads the same glyphs again with your current settings. "
            "Preview again before applying.",
        )
        self.page.connect(
            self.discard_button.clicked, lambda *args: self.contain(self.discard)()
        )
        self.tool.shell.set_actions(
            self.widget,
            refresh=self.discard,
            preview=self.preview_plan,
            apply=self.apply,
            ready=self.ready,
            dirty=self.dirty,
            apply_label="Build" if mode == "sansomatic" else "Apply Changes",
            more=(self.discard_button,),
        )

    def build_inputs(self) -> None:
        """Glyphs and masters in the left area."""
        inputs = self.page.inputs
        self.names_caption = QtGui.QLabel("Selected glyphs", self.widget)
        inputs.addWidget(self.names_caption)
        self.names_list = QtGui.QListWidget(self.widget)
        set_help(
            self.names_list,
            "Selected glyphs",
            "The glyphs the task changes, as selected in the Font window.",
        )
        inputs.addWidget(self.names_list, 1)
        button(
            self.widget,
            inputs,
            "Use selection",
            self.contain(self.reselect),
            "Replaces this list with the glyphs selected in the Font window. "
            "Discards the preview and turns off editing of composite bases.",
        )
        self.masters_input("one or all", title="Master")
        self.follow_masters()
        self.master_input.all_box.setChecked(True)

    def show_names(self) -> None:
        names = self.names or []
        self.names_caption.setText(f"Selected glyphs ({len(names)})")
        self.names_list.clear()
        for name in names:
            self.names_list.addItem(name)

    def values(self) -> tuple:
        return tuple(get(control.value) for control in self.controls)

    def planner_state(self) -> Any:
        values = [SimpleNamespace(value=value) for value in self.values()]
        if self.mode == "comb":
            return SimpleNamespace(strips=values[0], coverage=values[1])
        if self.mode == "sandblast":
            return SimpleNamespace(
                hole_count=values[0],
                radius=values[1],
                seed=values[2],
                hole_cache=self.cache,
                hole_settings=self.values(),
            )
        return SimpleNamespace(dimension_boxes=values)

    def capture(self) -> tuple:
        package = self.tool.shell.package()
        if package is None:
            raise ValueError("Open a font and select glyphs first.")
        masters = self.master_input.names()
        if self.names is None:
            self.names = self.tool.selected_names()
        glyphs = [package.findName(name) for name in self.names]
        if any(glyph is None or glyph.isNull for glyph in glyphs):
            raise ValueError("Selected glyphs changed; use selection again.")
        sources = tuple(
            (glyph.name, master, getattr(layer, "id", id(layer)), snapshot(layer))
            for glyph in glyphs
            for master in masters
            if (layer := glyph.findLayer(master)) is not None
        )
        return package, masters, glyphs, sources

    def build_plan(self) -> tuple:
        package, masters, glyphs, sources = self.capture()
        state = self.planner_state()
        facts = services.history.scan_auto_facts(package)
        plan = services.writer.collect(
            glyphs,
            masters,
            self.source_type.planner(state),
            facts,
            compatible=self.compatible.isChecked(),
            all_masters=self.tool.masters,
            allow_bases=self.bases.isChecked(),
        )
        key = (
            package.id,
            tuple(masters),
            sources,
            self.values(),
            self.compatible.isChecked(),
            self.bases.isChecked(),
        )
        return plan, facts, key

    def refresh(self) -> None:
        if not hasattr(self, "grid"):
            return
        self.plan, _, self.key = self.build_plan()
        self.show_names()
        identities = {
            f"{name} · {master}": (name, master)
            for name in self.names
            for master in self.tool.masters
        }
        self.grid.set_rows(
            [
                (
                    *identities.get(label, (label, self.tool.current)),
                    (change.name, change.old, change.problem or change.new),
                )
                for label, change in self.plan.rows
            ]
        )
        if not self.names:
            summary = "Select glyphs in the Font window and press Use selection."
        elif self.plan.problems:
            summary = self.plan.problems[0]
        else:
            summary = f"{plural(self.plan.edits, 'change')} for {plural(len(self.names), 'selected glyph')}"
        # A problem stays above the settings; a count is only status text.
        self.subtitle.setText("" if self.names and not self.plan.problems else summary)
        self.tool.shell.set_status(summary, self.widget)
        if self.baseline is None:
            self.baseline = self.key

    def preview_plan(self) -> None:
        self.accepted = None
        self.refresh()
        if self.plan.problems or not self.plan.work:
            raise ValueError(
                self.plan.problems[0] if self.plan.problems else "Nothing to apply."
            )
        self.accepted = self.key
        # Sandblast cuts interior holes and Sansomatic excludes linked layers.
        note = ""
        if self.mode == "comb":
            note = links.preview(
                glyph.name
                for glyph, layer, edits in self.plan.work
                if links.formulas(layer) and _strips_change_extent(edits)
            )
        links.tooltip(self.tool.shell.status, ())
        self.tool.say(
            "Ready to apply the listed changes." + ("\n" + note if note else "")
        )

    def ready(self) -> bool:
        """Runs after every click, so it compares settings only; Apply scans the font."""
        if self.accepted is None:
            return False
        _, masters, _, *settings = self.accepted
        return self.key == self.accepted and (masters, settings) == (
            tuple(self.master_input.names()),
            [self.values(), self.compatible.isChecked(), self.bases.isChecked()],
        )

    def dirty(self) -> bool:
        return self.accepted is not None or self.key != self.baseline

    def discard(self) -> None:
        self.accepted = None
        self.cache.clear()
        self.refresh()
        self.baseline = self.key

    def reselect(self) -> None:
        self.names = self.tool.selected_names()
        self.bases.setChecked(False)
        self.discard()

    def apply(self) -> None:
        plan, facts, key = self.build_plan()
        if key != self.accepted or plan.problems:
            self.accepted = None
            self.refresh()
            self.baseline = self.key
            raise ValueError("The glyphs or settings changed. Preview again.")
        self.accepted = None
        result = services.writer.apply_work(
            plan.work,
            self.model.TITLE,
            facts,
            self.source_type.editor(self.planner_state()),
            allow_bases=self.bases.isChecked(),
        )
        self.discard()
        linked = result.get("linked", {})
        links.tooltip(self.tool.shell.status, linked)
        self.tool.say(
            f"Made {plural(result['edits'], 'change')} on {plural(result['layers'], 'layer')}. "
            f"{result.get('pending_note', '')}"
            + ("\n" + links.result(linked) if linked else "")
        )

    def chosen(self, name: str, layer: Any) -> None:
        self.capture()
        if self.tool.preview is not None:
            self.tool.preview.load(name, layer)
