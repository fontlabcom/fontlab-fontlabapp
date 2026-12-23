# this_file: src/fontlabapp/proof/extrema/ui.py
# SPDX-License-Identifier: Apache-2.0
"""Retain all-layer extrema coordinates beside the required exact-layer proof."""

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


def _result() -> tuple:
    """Retain source coordinate messages even if the subsequent proof tab fails."""
    try:
        return run("all"), ""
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
            "Shows the highest and lowest y coordinates in font units across all "
            "master and auxiliary layers of the font. Double-click a row to open its layer.",
            _result,
            _rows,
            lambda result: result[1] or "Opened both layers in a new Glyph tab.",
        )
        self.refresh_button.setText("Run Again")
        set_help(
            self.refresh_button,
            "Run Again",
            "Checks the whole font again and opens both layers in another Glyph tab.",
        )
        self._links = link_layers(
            self.output, QtCore, QtGui, self._layers, self.status.setText
        )
        self.resize(460, 190)

    def _layers(self) -> tuple:
        if self.report is None:
            return None, ()
        result = self.report[0]
        return result.source, result.layers
