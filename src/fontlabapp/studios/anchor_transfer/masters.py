# this_file: src/fontlabapp/studios/anchor_transfer/masters.py
# SPDX-License-Identifier: Apache-2.0
"""Between masters tab: Mirror Across Masters as a dry run, then one Undo step.

Copies each selected glyph's anchors from one master ("From master", the
current master by default) into the ticked masters ("To masters", every
other master by default). "Scale x to width" is on and "Missing
anchors only" off, as in the original; positions round half up.
Apply writes one ``Anchor Transfer: mirror anchors <subject>`` Undo step.
"""

from typing import Any

from PythonQt import QtGui

from fontlabapp.core.scripting import _native_id
from fontlabapp.qt.help import set_help

from .._kerning_ui import check, combo, get, row
from .._tool_page import MasterTicks
from . import transfer
from ._panel import SCALE_HELP, AnchorPanel


class MastersPanel(AnchorPanel):
    """Mirror Across Masters."""

    ACTION = "Copy"
    APPLY_HELP = (
        "Copies each selected glyph’s anchors to the ticked masters as one Undo step. "
        "Automatic layers are skipped. Coordinates round to whole font units."
    )
    UNDO = "mirror anchors"
    USES_SELECTION = True

    def build_controls(self, form: Any) -> None:
        refresh = self.contain(self.refresh)
        self.source = row(
            self.widget,
            self.page.inputs,
            "From master",
            combo(self.widget, [], refresh),
            help="Use the anchors of each selected glyph in this master. "
            "This master stays unchanged even if ticked below.",
        )
        options = QtGui.QHBoxLayout()
        form.addLayout(options)
        self.scale = check(
            self.widget, options, transfer.SCALE_LABEL, True, refresh, help=SCALE_HELP
        )
        self.only_missing = check(
            self.widget,
            options,
            transfer.ONLY_MISSING,
            False,
            refresh,
            help="Adds anchors by name without moving existing anchors in the ticked masters.",
        )
        self.targets = MasterTicks(self.widget, title="To masters", on_change=refresh)
        set_help(
            self.targets.view,
            "To masters",
            "Tick the masters that should receive the selected glyphs’ anchors. "
            "The source master is always skipped.",
        )
        self.page.inputs.addWidget(self.page.embed(self.targets))
        self.filled_for: tuple = ()

    def fill_masters(self) -> None:
        """Refill the master lists only when the font's masters changed (keep the user's ticks)."""
        tool = self.tool
        key = (_native_id(tool.package), tuple(tool.masters))
        if key == self.filled_for:
            return
        self.filled_for = key
        self.source.blockSignals(True)
        self.source.clear()
        for master in tool.masters:
            self.source.addItem(master)
        if tool.current in tool.masters:
            self.source.setCurrentIndex(tool.masters.index(tool.current))
        self.source.blockSignals(False)
        self.targets.set_masters(
            tool.masters,
            tool.current,
            [m for m in tool.masters if m != tool.current],
        )

    def source_master(self) -> str:
        return str(get(self.source.currentText))

    def masters(self) -> list[str]:
        ticked = [
            self.tool.masters[n]
            for n in self.targets.ticked()
            if n < len(self.tool.masters)
        ]
        return transfer.mirror_targets(self.tool.masters, ticked, self.source_master())

    def plan(self) -> transfer.Dry | None:
        if self.tool.package is not None:
            self.fill_masters()
        return super().plan()

    def planner(self, glyphs: list[Any], masters: list[str]) -> Any:
        return transfer.mirror_planner(self.source_master(), bool(get(self.scale.isChecked)),
                                       bool(get(self.only_missing.isChecked)))  # fmt: skip


__all__ = ["MastersPanel"]
