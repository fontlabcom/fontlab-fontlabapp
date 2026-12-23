# this_file: src/fontlabapp/contours/dangerous_offcurves/ui.py
# SPDX-License-Identifier: Apache-2.0
"""Owned complete finding text for the full-font Dangerous Offcurves action."""

from typing import Any

import fontlabapp.contours.dangerous_offcurves.model as model
import fontlabapp.contours.dangerous_offcurves.native as api
from fontlabapp import _native
from fontlabapp.core.completion import install
from fontlabapp.core.scripting import close_script_dialog
from fontlabapp.proof.reports.layer_links import link_layers
from fontlabapp.qt.compact import compact_layout
from fontlabapp.qt.help import set_help


def dialog_type(qt: Any = None) -> type:
    """Bind the tiny window lazily to PythonQt or an explicitly injected Qt test API."""
    qt = _native("PythonQt") if qt is None else qt
    gui, core = qt.QtGui, qt.QtCore

    class Dialog(gui.QDialog):
        """Own complete selectable finding text; never clear the user's Output."""

        def __init__(self, parent: Any = None) -> None:
            """Read the complete snapshot before allocating native child controls."""
            report = api.run()
            text = model.render(report)
            gui.QDialog.__init__(self, parent)
            self._connections = []
            self._closed = self._closing = False
            self._completion_lifetime = install(self, model.KEY)
            try:
                self.setWindowTitle("Dangerous Offcurves")
                self.setWindowFlags(
                    core.Qt.Window
                    | core.Qt.WindowTitleHint
                    | core.Qt.WindowSystemMenuHint
                    | core.Qt.WindowCloseButtonHint
                    | core.Qt.WindowMinMaxButtonsHint
                )
                self.setModal(False)
                self.resize(620, 480)
                root = compact_layout(gui.QVBoxLayout(self))
                self.output = gui.QPlainTextEdit(self)
                self.output.setReadOnly(True)
                self.output.setPlainText(text)
                root.addWidget(self.output)
                self.status = gui.QLabel(self)
                self.status.setTextFormat(core.Qt.PlainText)
                self.status.setWordWrap(True)
                self.status.hide()
                root.addWidget(self.status)
                self._links = link_layers(
                    self.output,
                    core,
                    gui,
                    lambda: (report.source, report.hits),
                    self.show_error,
                )
                set_help(
                    self.output,
                    "Dangerous Offcurves",
                    f"Lists glyphs with handles less than {report.threshold} font units from their "
                    "curve horizontally or vertically. The scan covers all foreground "
                    "layers in the whole font and opens the affected layers in a Glyph tab. "
                    "Double-click a row to open its layer.",
                )
                self.output.setFocus()
            except BaseException:
                self._completion_lifetime.stop()
                self.deleteLater()
                raise

        def show_error(self, message: str) -> None:
            """Keep the original results visible if a layer can no longer be opened."""
            self.status.setText(message)
            self.status.show()

        def reject(self) -> None:
            """Escape uses owned Close; native Close rejection can finish reentrantly."""
            if self._closing:
                gui.QDialog.reject(self)
            elif not self._closed:
                self.close()

        def closeEvent(self, event: Any) -> None:
            """Disconnect completion before native close and deferred deletion."""
            self._closed = self._closing = True
            try:
                close_script_dialog(self, event, model.KEY)
            finally:
                self._closing = False

    return Dialog
