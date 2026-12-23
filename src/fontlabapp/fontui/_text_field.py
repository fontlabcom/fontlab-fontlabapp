# this_file: src/fontlabapp/fontui/_text_field.py
# SPDX-License-Identifier: Apache-2.0
"""A text field that keeps the Return key.

What: ``text_field(parent)`` makes a ``QLineEdit`` whose Return and Enter stop at the field.
Why: a plain field passes Return on to its ``QDialog``, which then presses the
blue button. A preview text or a filter that acts while the user types must not
apply changes to the font. ``returnPressed`` still works.
Used by the row below the preview, the glyph list and the filter of tables.
"""

from typing import Any

from PythonQt import QtCore, QtGui

from ..qt.properties import value


def text_field(parent: Any) -> Any:
    class TextField(QtGui.QLineEdit):
        def keyPressEvent(self, event: Any) -> None:  # noqa: N802 - Qt name
            QtGui.QLineEdit.keyPressEvent(self, event)  # PythonQt has no super() here
            if value(event, "key") in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                event.accept()

    return TextField(parent)
