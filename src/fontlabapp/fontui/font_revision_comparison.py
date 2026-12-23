# this_file: src/fontlabapp/fontui/font_revision_comparison.py
# SPDX-License-Identifier: Apache-2.0
"""S62 Font Revision Comparison: cross-font difference reports.

Routes reuse the capture/render pair of Report Composite Differences and Report
Glyph Set Differences (current font against the other open fonts). Read-only.
Either tab can launch the explicit two-font and master comparison dialog.
"""

from typing import Any

import PythonQt

from fontlabapp.core import scripting
from fontlabapp.proof.crossfont import ui
from fontlabapp.proof.crossfont.model import COMPOSITES_HELP, SETS_HELP
from fontlabapp.qt.help import set_help
from .snapshot_audit import SnapshotAuditTab, show_snapshots

_TITLES = {
    "Report Composite Differences": "Components",
    "Report Glyph Set Differences": "Glyph sets",
}

ABOUT = (
    "Source: https://github.com/fontlabcom/fontlab-fontlabapp\n"
    "Menus: https://github.com/fontlabcom/fontlab-python-scriptmix\n"
    "Credits: Jens Kutilek (MIT, Copyright (c) 2017) composite and glyph-set workflows; FontLab App contributors (Apache-2.0)."
)


class RevisionTab(SnapshotAuditTab):
    """Offer the explicit comparison alongside either current-font report."""

    output_type = ui.output_type(PythonQt)
    window_big = True

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.compare_button = PythonQt.QtGui.QPushButton(
            "Compare Open Font Revisions…", self.widget
        )
        set_help(
            self.compare_button,
            "Compare Open Font Revisions",
            "Choose two open fonts and masters to compare glyph fields and inspect each difference.",
        )
        self.shell.set_actions(
            self,
            refresh=self.refresh,
            more=[self.compare_button],
            primary=self.compare_button,
        )
        self.connect(self.compare_button.clicked, self.compare)

    def compare(self, *args: Any) -> None:
        try:
            dialog = scripting.revision_compare_dialog_type()
            scripting.show_script_dialog(dialog, dialog.KEY)
        except Exception as error:
            self.set_message(str(error))


def routes() -> tuple:
    """Build the route table lazily so importing stays free of native modules."""
    from time import monotonic

    from fontlabapp.proof.crossfont import model, native

    state: dict = {}

    def capture(composites: bool):
        # One absolute 3.5 s deadline bounds the capture and the following render (as the old dialog did).
        state["deadline"] = monotonic() + 3.5
        return native.capture(composites=composites, deadline=state["deadline"])

    def render(function):
        return lambda snapshot: function(
            snapshot, deadline=state.get("deadline"), readable=True
        )

    return (
        (
            "Components",
            COMPOSITES_HELP,
            lambda: capture(True),
            render(model.composite_text),
            lambda snapshot: "Current font \u2192 first other open font.",
        ),
        (
            "Glyph sets",
            SETS_HELP,
            lambda: capture(False),
            render(model.glyph_sets_text),
            lambda snapshot: "Current font \u2192 every other open font.",
        ),
    )


def show(*, only: str | None = None, parent: Any = None) -> Any:
    """Open Font Revision Comparison, or only the named report's tab."""
    return show_snapshots(
        "Font Revision Comparison",
        routes(),
        ABOUT,
        parent=parent,
        tab_type=RevisionTab,
        only=_TITLES.get(only, only),
    )
