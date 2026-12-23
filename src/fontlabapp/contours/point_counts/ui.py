# this_file: src/fontlabapp/contours/point_counts/ui.py
# SPDX-License-Identifier: Apache-2.0
"""Show Point Counter through the shared owned snapshot panel."""

from typing import Any

import fontlabapp.contours.point_counts.native as api
from fontlabapp.proof.reports.snapshot_ui import SnapshotTextDialog


class PointCountsDialog(SnapshotTextDialog):
    """Keep this report's source contract on the shared Refresh/Close lifecycle."""

    KEY = "point_counter"

    def __init__(self, parent: Any = None) -> None:
        """Build the complete report before showing the modeless panel."""
        super().__init__(
            parent,
            "Point Counter",
            self.KEY,
            "Counts nodes and handles in every foreground layer of the selected glyphs, "
            "excluding components. A question mark flags a total that matches neither "
            "of the two previous layers. The second layer is compared with the first.",
            lambda: api.capture(),
            lambda report: api.render(report, glyph_first=True),
            lambda report: (
                f"Glyphs counted: {len(report)}. Repeated glyphs count separately."
            ),
            refresh_help="Recounts points for the current selection after you edit a "
            "contour or select different glyphs.",
        )
