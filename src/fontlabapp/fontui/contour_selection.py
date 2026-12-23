# this_file: src/fontlabapp/fontui/contour_selection.py
# SPDX-License-Identifier: Apache-2.0
"""Three staged contour-selection tools sharing the existing guarded native writer.

Selection alone changes: no geometry, notification or history transaction.
The original Pedro Arilla selection policies remain in contours.selection.
"""

from time import monotonic
from typing import Any

from PythonQt import QtGui

import fontlabapp.fontui as fontui  # noqa: PLR0402 - native package lookup
from fontlabapp.contours.selection.model import plan
from fontlabapp.contours.selection.native import apply, capture
from fontlabapp.masters.layers import selection
from fontlabapp.qt.help import set_help
from fontlabapp.qt.widgets import _cleanup_failure
from fontlabapp.studios import TabSpec

from .lifecycle import Owned

MODES = (
    ("Whole contours", "contours"),
    ("Between nodes", "partial"),
    ("Small contours", "small"),
)
DIRECTIONS = {
    "contours": "Select every contour that has a selected node or handle.",
    "partial": "Select between pairs of selected nodes. An unpaired node starts a range that continues across contours.",
    "small": "Replace the layer’s selection with contours below the area limit.",
}


def selected() -> Any:
    """Capture the first explicit glyph/layer for the read-only preview."""
    source = selection.capture(monotonic() + 2)
    if not source.occurrences:
        raise ValueError("Select a glyph layer before opening Contour Selection.")
    return source.occurrences[0]


def _text(field: Any) -> str:
    value = field.text
    return str(value() if callable(value) else value)


class SelectionTab(Owned):
    """Keep a separate accepted selection plan per tab until Apply or Discard."""

    def __init__(self, shell: Any, mode: str, occurrence: Any):
        super().__init__(shell.widget)
        self.shell, self.mode, self.occurrence = shell, mode, occurrence
        self.source = self.target = None
        self.accepted_input = None
        hint = QtGui.QLabel(DIRECTIONS[mode], self.widget)
        hint.setWordWrap(True)
        self.layout.addWidget(hint)
        line = QtGui.QHBoxLayout()
        self.layout.addLayout(line)
        if mode == "small":
            label = QtGui.QLabel("Area below", self.widget)
            line.addWidget(label)
            self.limit = QtGui.QLineEdit(self.widget)
            self.limit.setText("100")
            self.limit.setMaximumWidth(76)
            self.limit.setAccessibleName("Area below")
            line.addWidget(self.limit)
            units = QtGui.QLabel("units²", self.widget)
            line.addWidget(units)
            help_text = (
                "Selects contours strictly smaller than this area in square font units. "
                "Open contours are measured as if closed. Other selections in this layer are cleared."
            )
            set_help(self.limit, "Area below", help_text, label=label)
            set_help(units, "Area below", help_text)
        line.addStretch(1)
        discard = QtGui.QPushButton("Discard preview", self.widget)
        line.addWidget(discard)
        set_help(
            discard,
            "Discard preview",
            "Clears the highlights and proposed selection on this tab. The layer stays unchanged.",
        )
        self.connect(discard.clicked, lambda *args: self.discard())
        self.table = fontui.glyph_table(
            ("Glyph", "Layer", "Contour", "Now", "After", "Area"),
            self.widget,
        )
        self.layout.addWidget(shell.embed(self.table), 1)
        self.table.view.setColumnHidden(5, mode != "small")
        set_help(
            self.table.view,
            "Contour selection",
            "Compare selected node counts before and after the change in each contour. "
            "The Small contours tab also lists areas in square font units.",
        )
        self.connect(self.table.row_selected, self.row_selected)
        shell.set_actions(
            self,
            refresh=self.refresh,
            preview=self.preview_changes,
            apply=self.apply_changes,
            dirty=lambda: self.target is not None,
            ready=self.ready,
            apply_label="Apply Selection",
        )
        self.refresh()

    def row_selected(self, name: str, layer: str) -> None:
        try:
            self.shell.preview.load(name, layer)
        except Exception as error:  # noqa: BLE001 - contain native Qt callback failures
            self.shell.set_status(f"Preview unavailable: {error}")

    def refresh(self) -> None:
        """Capture only the originally bound occurrence; never silently rebind."""
        self.target = self.accepted_input = None
        self.table.set_rows([])
        self.shell.preview.highlight(points=())
        current = selected()
        if (current.package_id, current.glyph_id, current.layer_id) != (
            self.occurrence.package_id,
            self.occurrence.glyph_id,
            self.occurrence.layer_id,
        ):
            raise ValueError(
                "The selected font, glyph or layer changed; reopen Contour Selection."
            )
        self.source = capture(area=self.mode == "small")
        self.show_counts()
        self.shell.preview.load(self.occurrence.glyph_name, self.occurrence.layer_name)
        self.shell.set_status(
            "Choose Preview Changes to see which nodes will be selected."
            if self.source.paths
            else "Choose a glyph layer with contours and reopen Contour Selection."
        )

    def discard(self) -> None:
        self.target = self.accepted_input = None
        self.show_counts()
        self.shell.preview.highlight(points=())
        self.shell.set_status("Preview cleared. The selection is unchanged.")

    def show_counts(self, target: Any = None) -> None:
        name, layer = self.occurrence.glyph_name, self.occurrence.layer_name
        self.table.set_rows(
            [
                (
                    name,
                    layer,
                    (
                        layer,
                        number + 1,
                        sum(path.selected),
                        sum(target.nodes[number]) if target is not None else "",
                        path.area if self.mode == "small" else "",
                    ),
                )
                for number, path in enumerate(self.source.paths)
            ]
        )

    def preview_changes(self) -> Any:
        """Plan without a setter and retain the exact reviewed inputs and source."""
        self.target = None
        if capture(area=self.mode == "small") != self.source:
            raise ValueError(
                "Selection or geometry changed; discard the preview and Refresh."
            )
        value = _text(self.limit) if self.mode == "small" else None
        target = plan(self.source.paths, self.mode, value)
        self.show_counts(target)
        self.shell.preview.highlight(
            points=tuple(
                (ci, ni)
                for ci, nodes in enumerate(target.nodes)
                for ni, chosen in enumerate(nodes)
                if chosen
            )
        )
        self.target, self.accepted_input = target, value
        self.shell.set_status(
            f"Preview shows {target.paths} selected contours. The layer is unchanged."
        )
        return target

    def ready(self) -> bool:
        value = _text(self.limit) if self.mode == "small" else None
        return (
            self.target is not None
            and value == self.accepted_input
            and capture(area=self.mode == "small") == self.source
        )

    def apply_changes(self) -> int:
        if not self.ready():
            raise ValueError("Preview Changes first; inputs or selection changed.")
        count = apply(self.source, self.target)
        self.refresh()
        self.shell.set_status(f"{count} contours selected. Geometry was not changed.")
        return count


def show(parent: Any = None, *, font: Any = None, preview: Any = None) -> Any:
    """Open the three selection tabs with one captured, non-editing TGlyph."""
    occurrence = selected()
    shell = fontui.app_shell(
        "Contour Selection", "tglyph", parent=parent, package=lambda: occurrence.package
    )
    try:
        current_font = (font or fontui.current_font)()
        viewer = (preview or fontui.glyph_view)(
            current_font,
            shell.widget,
            name=occurrence.glyph_name,
            layer=occurrence.layer_name,
            controls=False,
            read_only=True,
        )
        shell.set_preview(viewer)
        shell.selection_tabs = []
        for title, mode in MODES:
            tab = shell.add_tab(
                TabSpec(
                    title,
                    lambda owner, mode=mode: fontui._construct(
                        SelectionTab, owner, mode, occurrence
                    ),
                )
            )
            shell.selection_tabs.append(tab)
        set_help(
            shell.refresh_button,
            "Refresh",
            "Reads the nodes and selection again in the layer you opened. Reopen this window to use a different layer.",
        )
        set_help(
            shell.preview_button,
            "Preview Changes",
            "Highlights the nodes that would be selected in the opening layer. The selection stays unchanged.",
        )
        set_help(
            shell.apply_button,
            "Apply Selection",
            "Selects the highlighted nodes in the opening layer. This changes only the selection and adds no Undo step.",
        )
        shell.set_about(
            "Independent adaptations after Pedro Arilla, glyphs-scripts (2018–2022), Apache-2.0.\n"
            "https://github.com/pedroarilla/glyphs-scripts\n"
            "Source and exact provenance: Scriptmix NOTICE and additional-tools.json."
        )
        shell.show()
    except BaseException as error:
        _cleanup_failure(shell, error)
        raise
    return shell
