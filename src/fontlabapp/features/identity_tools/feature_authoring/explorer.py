# this_file: src/fontlabapp/features/identity_tools/feature_authoring/explorer.py
# SPDX-License-Identifier: Apache-2.0
"""Keep the three read-only reports together under Feature Authoring."""

from typing import Any

from PythonQt import QtCore, QtGui

from fontlabapp.features.identity_tools.feature_explorer.alternate_preview import (
    Dialog as Alternates,
)
from fontlabapp.features.identity_tools.feature_explorer.ligature_finder import (
    Dialog as Ligatures,
)
from fontlabapp.features.identity_tools.feature_explorer.suffix_report import (
    Dialog as Suffixes,
)
from fontlabapp.features.identity_tools.table import selected_row
from fontlabapp.qt.help import set_help
from fontlabapp.qt.polish import polish
from fontlabapp.qt.properties import value


class Reports(QtGui.QTabWidget):
    """Share the studio's Refresh and text proof across the original dialogs."""

    def __init__(self, parent: Any) -> None:
        super().__init__(parent)
        set_help(
            self,
            "Feature Explorer",
            "Compare alternates or inspect ligature recipes and suffix pairs without editing the font.",
        )
        self.panels = []
        for title, dialog in (
            ("Alternates", Alternates),
            ("Ligatures", Ligatures),
            ("Suffixes", Suffixes),
        ):
            panel = dialog(self)
            self.panels.append(panel)
            panel.setWindowFlags(QtCore.Qt.Widget)
            panel.setMinimumSize(0, 0)
            polish(panel)
            panel.layout().setContentsMargins(0, 0, 0, 0)
            panel.close_button.hide()
            panel.installEventFilter(self)
            self.addTab(panel, title)
        alternate, ligature, suffix = self.panels
        alternate.apply_button.hide()
        self.base, self.scope = alternate.base, alternate.scope
        self.search, self.ligatures = ligature.search, ligature.table
        self.suffixes = suffix.table

    @property
    def reports(self) -> "Reports":
        """Expose currentChanged alongside the report controls for the studio."""
        return self

    def reload(self) -> None:
        self.panels[value(self, "currentIndex")].reload()

    def proof_text(self) -> str:
        panel = self.panels[value(self, "currentIndex")]
        if not panel._preview_valid:
            return ""
        if panel is self.panels[1] and (row := selected_row(panel)) >= 0:
            return "/" + panel.rows[row][0]
        return panel.proof_text()

    def eventFilter(self, watched: Any, event: Any) -> bool:
        # Forward Escape to the studio guard before QDialog hides a single page.
        if (
            event.type() == QtCore.QEvent.KeyPress
            and event.key() == QtCore.Qt.Key_Escape
        ):
            return QtGui.QApplication.sendEvent(self, event)
        return False

    def closeEvent(self, event: Any) -> None:
        for panel in self.panels:
            if panel.close() is False:
                event.ignore()
                return
        event.accept()
