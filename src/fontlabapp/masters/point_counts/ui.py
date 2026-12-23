# this_file: src/fontlabapp/masters/point_counts/ui.py
# SPDX-License-Identifier: Apache-2.0
"""Show master layer point counts in a resizable report."""

from typing import Any

import fontlabapp.masters.point_counts.model as model
import fontlabapp.masters.point_counts.native as api
from fontlabapp import _native
from fontlabapp.core.completion import install
from fontlabapp.core.scripting import close_script_dialog
from fontlabapp.proof.text_holder.editor import editor_type, literal_text
from fontlabapp.qt.compact import compact_layout
from fontlabapp.qt.help import set_help


def dialog_type(qt: Any = None) -> type:
    """Bind the tiny window lazily to PythonQt or an explicitly injected Qt test API."""
    qt = _native("PythonQt") if qt is None else qt
    gui, core = qt.QtGui, qt.QtCore

    class Output(editor_type(qt)):
        """Reuse literal MIME export without the editable helper's IME ingress."""

        def inputMethodEvent(self, event: Any) -> None:
            """Refuse preedit and commit input; this report is permanently read-only."""
            event.ignore()

    class Dialog(gui.QDialog):
        """Own a read-only snapshot; never clear the user's Output."""

        def __init__(self, parent: Any = None) -> None:
            """Read the complete snapshot before allocating native child controls."""
            text = model.render(api.capture())
            gui.QDialog.__init__(self, parent)
            self._connections = []
            self._closed = self._closing = False
            self._completion_lifetime = install(self, model.KEY)
            try:
                self.setWindowTitle("Master Point Counts")
                self.setWindowFlags(
                    core.Qt.Window
                    | core.Qt.WindowTitleHint
                    | core.Qt.WindowSystemMenuHint
                    | core.Qt.WindowCloseButtonHint
                    | core.Qt.WindowMinimizeButtonHint
                )
                self.setModal(False)
                self.resize(400, 300)
                root = compact_layout(gui.QVBoxLayout(self))
                self.output = Output(self)
                self.output.setReadOnly(True)
                self.output.setPlaceholderText(
                    "Select glyphs with master layers and run the tool again."
                )
                self.output.setPlainText(text)
                if literal_text(self.output) != text:
                    raise ValueError(
                        "The host cannot preserve the complete report text"
                    )
                root.addWidget(self.output)
                set_help(
                    self.output,
                    "Master Point Counts",
                    "Counts nodes, handles and contours in each master layer of the "
                    "selected glyphs. Totals include handles and exclude components. "
                    "Run the tool again after changing the selection.",
                )
                self.output.setFocus()
            except BaseException:
                self._completion_lifetime.stop()
                self.deleteLater()
                raise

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
