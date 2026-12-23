# this_file: src/fontlabapp/proof/extrema/ui.py
# SPDX-License-Identifier: Apache-2.0
"""Retain extrema coordinates beside the required exact-layer proof."""

from typing import Any

from fontlabapp.proof.reports.snapshot_ui import SnapshotTextDialog
from fontlabapp.proof.extrema.model import ProofError, run
from fontlabapp.glyphs.names.ui import QtCore, QtGui
from fontlabapp.proof.reports.layer_links import link_layers
from fontlabapp.qt.help import set_help


def _rows(result: tuple) -> str:
    """One line per winning layer, including tied or repeated glyphs."""
    high, low = result[0].highest, result[0].lowest
    return (
        f"{high.glyph} [{high.layer}] — Highest: {high.top}\n"
        f"{low.glyph} [{low.layer}] — Lowest: {low.bottom}\n"
    )


def _result(current: bool) -> tuple:
    """Retain source coordinate messages even if the subsequent proof tab fails."""
    try:
        return run("current" if current else "all"), ""
    except ProofError as error:
        return error.result, str(error)


class ExtremaDialog(SnapshotTextDialog):
    """Reuse complete owned report/completion mechanics; Run Again opens a tab."""

    KEY = "highest_lowest_layers"

    def __init__(self, parent: Any = None) -> None:
        super().__init__(
            parent,
            "Highest & Lowest Glyphs",
            self.KEY,
            "Find the highest and lowest y coordinates in font units. "
            "Double-click a row to open its layer.",
            lambda: _result(self.current_only.isChecked()),
            _rows,
            lambda result: result[1] or "Opened both layers in a new Glyph tab.",
            auto_refresh=False,
        )
        self.current_only = QtGui.QCheckBox("Current master only", self)
        set_help(
            self.current_only,
            "Current master only",
            "Limit the scan to the current master. Leave unchecked to include all masters and auxiliary layers.",
        )
        self.root.insertWidget(1, self.current_only)
        self._connect(self.current_only.toggled, self._clear_scope)
        self.refresh_button.setText("Run")
        set_help(
            self.refresh_button,
            "Run",
            "Checks the chosen layers and opens both winners in another Glyph tab.",
        )
        self._links = link_layers(
            self.output,
            QtCore,
            QtGui,
            self._layers,
            lambda text: self.status.setText(text),  # the layout can replace the label
        )
        self.resize(460, 190)

    def _clear_scope(self, *_: Any) -> None:
        self.report = None
        self.output.clear()
        self.status.clear()

    def refresh(self) -> None:
        if not self._closed:
            self.refresh_button.setText("Run Again")
            super().refresh()

    def _layers(self) -> tuple:
        if self.report is None:
            return None, ()
        result = self.report[0]
        return result.source, result.layers
