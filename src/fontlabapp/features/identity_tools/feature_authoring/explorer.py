# this_file: src/fontlabapp/features/identity_tools/feature_authoring/explorer.py
# SPDX-License-Identifier: Apache-2.0
"""Keep the three read-only reports together under Feature Authoring."""

from types import SimpleNamespace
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
from fontlabapp.fontui.dialog_page import StatusText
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
            panel.installEventFilter(self)
            panel.page.status.on_text = lambda text, p=panel: self._say(p, text)
            self.addTab(panel, title)
        alternate, ligature, suffix = self.panels
        for panel in (ligature, suffix):
            # The bar shows the buttons of the studio tab, not of one report.
            panel.page.process.addWidget(panel.apply_button, 0, QtCore.Qt.AlignRight)
            panel.apply_button.show()
        self.page = SimpleNamespace(
            areas={},
            status=StatusText(self),
            on_glyph=None,
            on_areas_changed=None,
            on_shown=None,
            share_width=lambda width: None,
        )
        self.page.status.hide()
        self.currentChanged.connect(lambda *args: self._show_status())
        self._show_status()
        self.base, self.scope = alternate.base, alternate.scope
        self.search, self.ligatures = ligature.search, ligature.table
        self.suffixes = suffix.table

    def _show_status(self) -> None:
        panel = self.panels[value(self, "currentIndex")]
        self.page.status.setText(str(value(panel.status, "text")))

    def _say(self, panel: Any, text: str) -> None:
        if panel is self.panels[value(self, "currentIndex")]:
            self.page.status.setText(text)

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
