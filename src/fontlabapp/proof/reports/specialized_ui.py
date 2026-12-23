# this_file: src/fontlabapp/proof/reports/specialized_ui.py
# SPDX-License-Identifier: Apache-2.0 AND MIT
"""Shared owned read-only reports: Refresh, selectable text and safe Close."""

from typing import Any

from fontlabapp.masters.node_report import (
    model as master_node_report,
    native as master_node_report_native,
)
from fontlabapp.contours.svg_path import (
    model as svg_path_commands,
    native as svg_path_commands_native,
)
from fontlabapp.proof.reports.snapshot_ui import SnapshotTextDialog


class MasterNodeReportDialog(SnapshotTextDialog):
    """Keep Reset's complete first-master report in the shared lifecycle."""

    KEY = "master_node_report"

    def __init__(self, parent: Any = None) -> None:
        super().__init__(
            parent,
            "Master Node Compatibility Report",
            self.KEY,
            "Compares the selected glyphs in each master with the first master. "
            "Lists contours, nodes, handles and the first difference in node type. "
            "Leaves the outlines unchanged.",
            master_node_report_native.capture,
            master_node_report.render,
            lambda rows: f"{len(rows)} unique selected glyphs. No font changes.",
        )


class SvgPathCommandsDialog(SnapshotTextDialog):
    """Preserve Simon's own-path-only and unconditional Z command contract."""

    KEY = "svg_path_commands"

    def __init__(self, parent: Any = None) -> None:
        super().__init__(
            parent,
            "SVG Path Commands",
            self.KEY,
            "Shows SVG path commands for lines and cubic curves in the first selected "
            "layer, in font units. Components are omitted and Z closes every contour, "
            "even open or empty ones. Quadratic curves prevent the entire report.",
            svg_path_commands_native.capture,
            svg_path_commands.render,
            lambda rows: (
                f"Contours: {len(rows)}. No file saved."
                if rows
                else "Select a layer with contours and press Refresh."
            ),
            refresh_help="Rebuilds the commands from the first selected layer, including "
            "element transformations. Copy the text to use it in an SVG path.",
        )
