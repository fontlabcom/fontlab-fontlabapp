# this_file: src/fontlabapp/fontui/geometry_audit.py
# SPDX-License-Identifier: Apache-2.0
"""S60 Geometry Audit: contour reports over the existing snapshot owners.

Routes reuse the capture/render pair of each original report (Close But No
Cigar, Dangerous Offcurves, Dump to SVG Path Commands, both Point Counters
and Open Contours).
All are read-only; Dangerous Offcurves opens its exact-layer proof tab as it
always did, only when requested.
"""

from functools import partial
from typing import Any

from PythonQt import QtCore, QtGui

from fontlabapp.proof.reports.layer_links import link_layers
from ..qt.properties import value
from .open_contours import OpenContoursTab, routes as open_contour_routes
from .snapshot_audit import SnapshotAuditTab, show_snapshots

_TITLES = {
    "Close But No Cigar": "Near misses",
    "Dangerous Offcurves": "Handles",
    "Dump to Svg Path Commands": "SVG paths",
    "Point Counter (Master Layers)": "Master points",
    "Point Counter": "All points",
    "Open Contours App": "Open Contours",
}

ABOUT = (
    "Source: https://github.com/fontlabcom/fontlab-fontlabapp\n"
    "Menus: https://github.com/fontlabcom/fontlab-python-scriptmix\n"
    "\nCredits\n"
    "Simon Cozens (MIT) — Close But No Cigar and Dump to SVG\n"
    "Alex Slobzheninov (Apache-2.0) — Dangerous Offcurves and Point Counter\n"
    "Point Counter (Master Layers) — independent implementation inspired by "
    "Reza Bohloul's Point Counter (no licence declared, no code copied)\n"
    "FontLab App contributors (Apache-2.0)"
)


class GeometryTab(SnapshotAuditTab):
    """The handle scan already opens a proof. A row reopens just that layer."""

    on_demand = True
    window_big = True
    by_title = {"Open Contours": OpenContoursTab}
    refresh_help = (
        "Runs only this report. Open Contours scans all masters. Handles scans the whole font "
        "and opens affected layers in a new Glyph tab."
    )

    def __init__(self, shell: Any, title: str, *parts: Any) -> None:
        super().__init__(shell, title, *parts)
        if title == "Handles":
            self._links = link_layers(
                self.output, QtCore, QtGui, self._layers, self.set_message
            )

    def _layers(self) -> tuple:
        return (self.report.source, self.report.hits) if self.report else (None, ())


def routes() -> tuple:
    """Build the route table lazily so importing stays free of native modules."""
    from fontlabapp.contours.dangerous_offcurves import (
        model as offcurves_model,
        native as offcurves_native,
    )
    from fontlabapp.contours.near_miss import model as near_model, native as near_native
    from fontlabapp.contours.point_counts import native as counts
    from fontlabapp.contours.svg_path import model as svg_model, native as svg_native
    from fontlabapp.masters.point_counts import (
        model as master_model,
        native as master_native,
    )

    return (
        (
            "Near misses",
            "Checks the displayed layer of each selected glyph, or its first layer in the Font window. "
            "Flags angles off by less than 2°, stems by less than 5% and nodes by less than 2 font units.",
            near_native.capture,
            near_model.render,
            lambda rows: f"Checked {len(rows)} selected glyphs, including repeats.",
        ),
        (
            "SVG paths",
            "Copy SVG path commands for the first selected layer. "
            "Components are omitted and Z closes every contour, even open ones.",
            svg_native.capture,
            svg_model.render,
            lambda rows: (
                f"Contours: {len(rows)}."
                if rows
                else "Select a layer with contours and refresh."
            ),
        ),
        (
            "Master points",
            "Counts nodes, handles and contours in every master layer of the selected glyphs. "
            "Skips components and auxiliary layers.",
            master_native.capture,
            master_model.render,
            lambda rows: (
                f"Master layers: {len(rows)}."
                if rows
                else "Select glyphs with master layers and refresh."
            ),
        ),
        (
            "All points",
            "Counts points on all foreground layers of the selected glyphs, excluding components. "
            "A question mark flags a total different from the previous one or two layers.",
            counts.capture,
            partial(counts.render, glyph_first=True),
            lambda rows: (
                f"Glyphs counted: {len(rows)}. Repeated glyphs count separately."
            ),
        ),
        (
            "Handles",
            "Checks all foreground layers in the whole font for handles less than 0.05 font units from a curve. "
            "Opens the affected layers in a Glyph tab. Double-click a row to open just that layer.",
            lambda: offcurves_native.run(),
            offcurves_model.render,
            lambda report: "Checked handles throughout the font.",
        ),
        *open_contour_routes(),
    )


def show(*, only: str | None = None, parent: Any = None) -> Any:
    """Open Geometry Audit, or only the named report's tab."""
    shell = show_snapshots(
        "Geometry Audit",
        routes(),
        ABOUT,
        parent=parent,
        only=_TITLES.get(only, only),
        tab_type=GeometryTab,
    )
    if only is None:
        # Seven tabs with native padding: as wide as the current text size needs.
        tabs = value(shell.tabs.tabBar(), "sizeHint").width()
        shell.widget.setMinimumWidth(tabs + 24)
    return shell
