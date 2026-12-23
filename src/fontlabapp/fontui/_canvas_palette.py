# this_file: src/fontlabapp/fontui/_canvas_palette.py
# SPDX-License-Identifier: Apache-2.0
"""Per-paint semantic colors for the glyph canvases, taken from the widget palette."""

from typing import Any as _Any

from fontlabapp.qt.properties import value as _value

__all__ = []

_DARK = {
    "background": "#202124",
    "box": "#292b30",
    "guide": "#737780",
    "baseline": "#a6aab2",
    "fill": "#737b86",
    "outline": "#eeeeee",
    "component": "#587a9c",
    "handle": "#a5a9b0",
    "on_curve": "#72baff",
    "off_curve": "#ffa17e",
    "start": "#81d991",
    "selected": "#ffb35c",
    "anchor": "#e6a0e6",
    "missing": "#a5a9b0",
    "band": "#72baff",
    "overlay": "#91bdea",
    "highlight": "#ff81a2",
    "bearing": "#72baff",
    "kern_negative": "#ff8585",
    "kern_positive": "#81d991",
    "glyph": "#eeeeee",
}


def _paint_hint(painter: _Any, canvas: _Any, text: str, colors: dict[str, str]) -> None:
    """One short line in the middle of an empty preview: what to do to see something."""
    from PythonQt import QtCore, QtGui

    painter.setPen(QtGui.QPen(QtGui.QColor(colors.get("hint", "#808080"))))
    painter.drawText(_value(canvas, "rect"), QtCore.Qt.AlignCenter, text)


# The preview still works; the tooltip keeps the compiler's own words.
_PLAIN = {
    "features not compiled": "Shown without OpenType features: the feature code has an error.",
    "kerning not compiled": "Shown without kerning: it could not be compiled.",
}


def _plain_note(note: str) -> str:
    """The sentence for a compiler error; any other note as it is."""
    return next((text for start, text in _PLAIN.items() if note.startswith(start)), note)


def _quiet_label(parent: _Any, silent: tuple[str, ...] = ()) -> _Any:
    """A line under an embedded preview that takes no room while it has nothing to say."""
    from PythonQt import QtGui

    class QuietLabel(QtGui.QLabel):
        def setText(self, text: str) -> None:
            parts = [part for part in text.split("; ") if part not in silent]
            told = "; ".join(_plain_note(part) for part in parts)
            told = told.replace(".; ", ". ")
            QtGui.QLabel.setText(self, told)
            self.setToolTip(text)
            self.show() if told else self.hide()

    label = QuietLabel(parent)
    label.hide()
    return label


def _canvas_colors(widget: _Any, light: dict[str, str]) -> dict[str, str]:
    """Colors for one paint, from the widget's own palette: they follow the FontLab theme.

    Background and glyph use Base and Text. FontLab's "dark glyph canvas" option
    is not read: it would put a white box into a dark window (Issue 280).
    """
    from PythonQt import QtGui

    palette = _value(widget, "palette")
    group = (
        QtGui.QPalette.Active
        if _value(widget, "isActiveWindow")
        else QtGui.QPalette.Inactive
    )
    enabled = _value(widget, "isEnabled")
    if not enabled:
        group = QtGui.QPalette.Disabled
    background = palette.color(group, QtGui.QPalette.Base)
    foreground = palette.color(group, QtGui.QPalette.Text).name()
    dark = background.lightness() < 128
    colors = {key: _DARK[key] if dark else color for key, color in light.items()}
    colors["background"] = background.name()
    colors["hint"] = palette.color(group, QtGui.QPalette.PlaceholderText).name()
    for key in ("outline", "glyph"):
        if key in colors:
            colors[key] = foreground
    colors["selection_background"] = palette.color(
        group, QtGui.QPalette.Highlight
    ).name()
    colors["selection_foreground"] = palette.color(
        group, QtGui.QPalette.HighlightedText
    ).name()
    if not enabled:
        # Keep disabled marks readable while removing their active semantic accents.
        for key, color in colors.items():
            if key not in (
                "background",
                "box",
                "fill",
                "selection_background",
                "selection_foreground",
            ):
                gray = QtGui.QColor(color).lightness()
                colors[key] = QtGui.QColor(gray, gray, gray).name()
    return colors
