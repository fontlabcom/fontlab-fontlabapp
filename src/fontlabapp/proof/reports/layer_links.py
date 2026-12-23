# this_file: src/fontlabapp/proof/reports/layer_links.py
# SPDX-License-Identifier: Apache-2.0
"""Open a single layer from an existing, selectable proof report."""

from collections.abc import Callable
from typing import Any

from fontlabapp.qt.properties import value


def link_layers(
    output: Any, core: Any, gui: Any, read: Callable, error: Callable[[str], None]
) -> Any:
    """Map text blocks to captured rows, without parsing glyph or layer names."""
    from fontlabapp.proof.tabs import named

    class Links(gui.QWidget):  # FontLab's PythonQt has no QObject
        def eventFilter(self, watched: Any, event: Any) -> bool:
            if value(event, "type") != core.QEvent.MouseButtonDblClick:
                return False
            try:
                if value(event, "button") != core.Qt.LeftButton:
                    return False
                source, rows = read()
                if not source or not rows:
                    return False
                # A line break in a name must never send a click to a different layer.
                if value(output, "blockCount") != len(rows) + 1:
                    raise ValueError(
                        "A name spans several lines. Use the proof tab instead."
                    )
                point = (
                    value(event, "position").toPoint()
                    if hasattr(event, "position")
                    else value(event, "pos")
                )
                cursor = output.cursorForPosition(point)
                index = value(cursor, "blockNumber")
                if not 0 <= index < len(rows):
                    return False
                row = rows[index]
                named.open_layer_rows(
                    ((row,),), expected_id=source[0], master=source[1]
                )
            except Exception as exc:  # contain native failures in the Qt event handler
                error(str(exc))
            return True

    links = Links(output)
    links.hide()  # only an event filter: it must not cover the report
    output.viewport().installEventFilter(links)
    return links
