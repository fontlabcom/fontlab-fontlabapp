# this_file: src/fontlabapp/masters/inspect/views.py
# SPDX-License-Identifier: Apache-2.0
"""Original native width lines and grouped ink-area bars, with shared paint containment."""

import itertools
from math import ceil
from typing import Any

from fontlabapp.qt.properties import value as qt_value
from fontlabapp.proof.inspect.views import MasterView, ProofView, QtCore, QtGui
from fontlabapp.masters.inspect.model import label_tops, nice_ticks, spread


def series_colors(widget: Any, count: Any) -> Any:
    """Count distinguishable colours derived from the palette accent (hue steps of the golden angle)."""
    base = QtGui.QColor(
        qt_value(widget, "palette").color(QtGui.QPalette.Active, QtGui.QPalette.Link)
    )
    hue = max(base.hsvHue(), 0)
    colors = []
    for i in range(count):
        color = QtGui.QColor()
        color.setHsv(
            int(hue + i * 137.5) % 360,
            max(base.hsvSaturation(), 150),
            min(max(base.value(), 170), 220),
        )
        colors.append(color)
    return colors


def _fit(painter: Any, text: str, span: float) -> str:
    """Leave a small gap between adjacent labels."""
    if painter.boundingRect(QtCore.QRectF(0, 0, 400, 20), 0, text).width() <= span - 2:
        return text
    return QtGui.QFontMetrics(painter.font()).elidedText(
        text, QtCore.Qt.ElideMiddle, max(0, int(span - 2))
    )


class Chart(MasterView):
    """Reuse the tested paint boundary while retaining original report/error names."""

    help_title = "Chart"
    cells = ()  # The angle gauge has no shortened labels.

    def __init__(self, parent: Any = None) -> None:
        MasterView.__init__(self, parent)
        self.report, self._paint_error = None, ""
        self.before_draw, self.on_error = None, self.report_error
        self.paint_error = ""

    def paintEvent(self, event: Any) -> None:
        """End the native painter even if drawing, finalization or reporting fails."""
        ProofView.paintEvent(self, event)
        self._paint_error = self.paint_error

    def report_error(self, text: str) -> None:
        """Preserve the original report callback for the owning visible dialog."""
        self._paint_error = text
        if self.report is not None:
            self.report(f"Drawing failed: {text}")


class LineChart(Chart):
    """Masters on x, advance width on y, one coloured line per glyph."""

    def __init__(self, parent: Any = None) -> None:
        """Draw the original chart labels, axes and complete data series."""
        Chart.__init__(self, parent)
        self.setMinimumSize(520, 300)
        (self.masters, self.series) = ([], [])

    def draw(self, painter: Any) -> None:
        """Draw the original chart labels, axes and complete data series."""
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        palette = qt_value(self, "palette")
        painter.fillRect(qt_value(self, "rect"), palette.color(QtGui.QPalette.Base))
        self.cells = []
        values = [v for (_, row) in self.series for v in row if v is not None]
        if not values or not self.masters:
            return
        text = QtGui.QColor(
            palette.color(QtGui.QPalette.Active, QtGui.QPalette.WindowText)
        )
        faint = QtGui.QColor(text)
        faint.setAlpha(40)
        ticks = nice_ticks(min(values), max(values))
        (low, high) = (ticks[0], ticks[-1] if ticks[-1] > ticks[0] else ticks[0] + 1)
        (left, right, top, bottom) = (
            56,
            qt_value(self, "width") - 110,
            18,
            qt_value(self, "height") - 34,
        )
        step = (right - left) / max(len(self.masters) - 1, 1)

        def x_of(i: Any) -> Any:
            """Draw the original chart labels, axes and complete data series."""
            return left + i * step if len(self.masters) > 1 else (left + right) / 2

        def y_of(v: Any) -> Any:
            """Draw the original chart labels, axes and complete data series."""
            return bottom - (v - low) / (high - low) * (bottom - top)

        small = QtGui.QFont(painter.font())
        small.setPointSizeF(small.pointSizeF() * 0.85)
        painter.setFont(small)
        for tick in ticks:
            y = y_of(tick)
            painter.setPen(faint)
            painter.drawLine(QtCore.QPointF(left, y), QtCore.QPointF(right, y))
            painter.setPen(text)
            painter.drawText(
                QtCore.QRectF(0, y - 8, left - 8, 16),
                int(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter),
                f"{tick:g}",
            )
        span = min(step - 4, 2 * left - 4)
        for i, master in enumerate(self.masters):
            painter.setPen(text)
            rect = QtCore.QRectF(x_of(i) - span / 2, bottom + 8, span, 18)
            self.cells.append((rect, master))
            painter.drawText(
                rect, int(QtCore.Qt.AlignHCenter), _fit(painter, master, span)
            )
        span = min(span, 62)
        colors = series_colors(self, len(self.series))
        rows = [
            [
                None if v is None else (QtCore.QPointF(x_of(i), y_of(v)), v)
                for (i, v) in enumerate(row)
            ]
            for (_, row) in self.series
        ]
        tops = {}
        for column in range(len(self.masters)):
            present = sorted(
                (row[column][0].y(), k)
                for (k, row) in enumerate(rows)
                if row[column] is not None
            )
            for (_, k), y in zip(
                present, label_tops([y for (y, _) in present], 16), strict=False
            ):
                tops[k, column] = y
        ends = [
            (row_points[-1][0].y() - 8, k)
            for (k, row_points) in enumerate(
                [[p for p in row if p is not None] for row in rows]
            )
            if row_points
        ]
        end_tops = {
            k: y
            for ((_, k), y) in zip(
                sorted(ends), spread([y for (y, _) in sorted(ends)], 16), strict=False
            )
        }
        label = QtGui.QFont(small)
        label.setBold(True)
        for k, ((name, _), color) in enumerate(zip(self.series, colors, strict=False)):
            pen = QtGui.QPen(color)
            pen.setWidthF(2.2)
            painter.setPen(pen)
            points = [p for p in rows[k] if p is not None]
            for (a, _), (b, _) in itertools.pairwise(points):
                painter.drawLine(a, b)
            painter.setBrush(QtGui.QBrush(color))
            for column, entry in enumerate(rows[k]):
                if entry is None:
                    continue
                (point, v) = entry
                painter.drawEllipse(point, 3.5, 3.5)
                painter.drawText(
                    QtCore.QRectF(point.x() - span / 2, tops[k, column], span, 16),
                    int(QtCore.Qt.AlignHCenter),
                    _fit(painter, f"{v:g}", span),
                )
            if k in end_tops:
                painter.setFont(label)
                painter.drawText(
                    QtCore.QRectF(right + 34, end_tops[k], 76, 16),
                    int(QtCore.Qt.AlignVCenter),
                    name,
                )
                painter.setFont(small)


class BarChart(Chart):
    """Groups of bars: one group per glyph, one bar per master, shared y scale."""

    def __init__(self, parent: Any = None) -> None:
        """Draw the original chart labels, axes and complete data series."""
        Chart.__init__(self, parent)
        self.setMinimumSize(560, 300)
        (self.masters, self.groups) = ([], [])

    def draw(self, painter: Any) -> None:
        """Draw the original chart labels, axes and complete data series."""
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        palette = qt_value(self, "palette")
        painter.fillRect(qt_value(self, "rect"), palette.color(QtGui.QPalette.Base))
        self.cells = []
        values = [v for (_, row) in self.groups for v in row]
        if not values:
            return
        text = QtGui.QColor(
            palette.color(QtGui.QPalette.Active, QtGui.QPalette.WindowText)
        )
        faint = QtGui.QColor(text)
        faint.setAlpha(40)
        ticks = nice_ticks(0, max(values))
        high = ticks[-1] or 1
        (left, right, top, bottom) = (
            56,
            qt_value(self, "width") - 12,
            34,
            qt_value(self, "height") - 30,
        )
        small = QtGui.QFont(painter.font())
        small.setPointSizeF(small.pointSizeF() * 0.85)
        painter.setFont(small)
        colors = series_colors(self, len(self.masters))
        widest = max(
            (
                painter.boundingRect(QtCore.QRectF(0, 0, 400, 20), 0, m).width()
                for m in self.masters
            ),
            default=0,
        )
        # Limit the legend to three rows so the bars retain their scale.
        cols = max(1, ceil(len(self.masters) / 3), int((right - left) / (widest + 26)))
        span = (right - left) / cols
        for i, (master, color) in enumerate(zip(self.masters, colors, strict=True)):
            row, col = divmod(i, cols)
            x, y = left + col * span, 6 + row * 20
            top = y + 28
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QBrush(color))
            painter.drawRoundedRect(QtCore.QRectF(x, y + 4, 10, 10), 2, 2)
            painter.setPen(text)
            rect = QtCore.QRectF(x + 14, y, span - 22, 18)
            self.cells.append((rect, master))
            painter.drawText(
                rect, int(QtCore.Qt.AlignVCenter), _fit(painter, master, span - 22)
            )
        for tick in ticks:
            y = bottom - tick / high * (bottom - top)
            painter.setPen(faint)
            painter.drawLine(QtCore.QPointF(left, y), QtCore.QPointF(right, y))
            painter.setPen(text)
            painter.drawText(
                QtCore.QRectF(0, y - 8, left - 8, 16),
                int(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter),
                f"{tick / 1000:g}k",
            )
        group = (right - left) / len(self.groups)
        bar = min(28, group * 0.8 / max(len(self.masters), 1))
        for g, (name, row) in enumerate(self.groups):
            start = left + g * group + (group - bar * len(row)) / 2
            for m, (value, color) in enumerate(zip(row, colors, strict=False)):
                height = value / high * (bottom - top)
                rect = QtCore.QRectF(
                    start + m * bar + 1, bottom - height, bar - 2, height
                )
                painter.setPen(QtCore.Qt.NoPen)
                painter.setBrush(QtGui.QBrush(color))
                painter.drawRoundedRect(rect, 2, 2)
            painter.setPen(text)
            painter.drawText(
                QtCore.QRectF(left + g * group, bottom + 6, group, 18),
                int(QtCore.Qt.AlignHCenter),
                name,
            )
