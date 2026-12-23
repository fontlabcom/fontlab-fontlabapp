# this_file: src/fontlabapp/contours/near_miss/ui.py
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Own the complete Simon Cozens near-miss report in the existing shared shell."""

from typing import Any

import fontlabapp.contours.near_miss.model as report
import fontlabapp.contours.near_miss.native as native
from fontlabapp.proof.reports.snapshot_ui import SnapshotTextDialog


class NearMissDialog(SnapshotTextDialog):
    """Modeless selectable report with atomic Refresh and owned Close cleanup."""

    KEY = "near_miss"

    def __init__(self, parent: Any = None) -> None:
        super().__init__(
            parent,
            "Close But No Cigar",
            self.KEY,
            "Flags angles off by less than 2°, stem lengths off by less than 5% and "
            "node positions off by less than 2 font units. Checks the displayed layer "
            "of each selected glyph, or its first layer in the Font window.",
            native.capture,
            report.render,
            lambda rows: (
                f"Glyphs checked: {len(rows)}. Repeated glyphs count separately."
            ),
            refresh_help="Checks the selection against each layer’s master again. "
            "The suggestions leave the outlines unchanged.",
        )
