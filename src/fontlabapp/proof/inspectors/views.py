# this_file: src/fontlabapp/proof/inspectors/views.py
# SPDX-License-Identifier: Apache-2.0
"""Complete spacing and contour-order painters on the shared safe paint boundary."""

from math import ceil
from typing import Any

from fontlabapp.proof.inspect.views import ProofView, QtCore, QtGui
from fontlabapp.proof.inspectors.model import muted
from fontlabapp.qt.help import escape_help, set_help
from fontlabapp.qt.properties import value

MARGIN = 24


def outline_path(contours: Any) -> Any:
    """QPainterPath from contours given as [(x, y, on)] lists (cubic for two handles)."""
    from fontlab_pens.qt import QPainterPathPen, draw_onoff_contours

    pen = QPainterPathPen(path=QtGui.QPainterPath())
    # Contours with no on-curve point stay undrawn (pens would draw a TrueType loop).
    draw_onoff_contours([c for c in contours if any(p[2] for p in c)], pen)
    return pen.path


def fit_transform(rect: Any, width: Any, height: Any, margin: Any = 16) -> Any:
    """QTransform mapping font units in rect (y up) into a width × height widget (y down)."""
    if rect.width() <= 0 or rect.height() <= 0:
        return QtGui.QTransform()
    scale = min(
        (width - 2 * margin) / rect.width(),
        (height - 2 * margin) / rect.height(),
    )
    if scale <= 0:
        return QtGui.QTransform()
    dx = (width - rect.width() * scale) / 2 - rect.x() * scale
    dy = (height + rect.height() * scale) / 2 + rect.y() * scale
    return QtGui.QTransform(scale, 0, 0, -scale, dx, dy)


class Canvas(ProofView):
    """Original fitted spacing preview, boxes and both sidebearing labels."""

    def __init__(self, owner: Any) -> None:
        """Retain the original owner and None success diagnostic interface."""
        QtGui.QWidget.__init__(self)
        self.owner = owner
        self.paint_error = None
        self.before_draw = owner.draw_guard
        self.on_error = owner.paint_report
        self.setMinimumSize(560, 240)

    def paintEvent(self, event: Any) -> None:
        """Reuse painter finalization and preserve the original no-error None."""
        ProofView.paintEvent(self, event)
        if self.paint_error and self.owner is not None:
            try:
                self.owner.paint_cleanup()
            except Exception as error:  # noqa: BLE001 - contain native paint cleanup
                self.paint_error += "; cleanup: " + repr(error)
        if not self.paint_error:
            self.paint_error = None

    def draw(self, painter: Any) -> None:
        """Paint the complete original geometry, guides, labels and selectors."""
        owner = self.owner
        palette = self.palette
        painter.fillRect(self.rect, palette.color(QtGui.QPalette.Base))
        rows = owner.rows
        if not rows:
            painter.setPen(QtGui.QColor(muted(self)))
            painter.drawText(
                self.rect,
                int(QtCore.Qt.AlignCenter),
                owner.empty_message(),
            )
            return
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        total = rows[-1][1] + rows[-1][2]
        top, bottom = owner.ascender, owner.descender
        labels = 44 if owner.show_numbers.isChecked() else 8
        scale = min(
            (self.width - 2 * MARGIN) / max(total, 1),
            (self.height - 2 * MARGIN - labels) / max(top - bottom, 1),
        )
        left = (self.width - total * scale) / 2
        spare = self.height - 2 * MARGIN - labels - (top - bottom) * scale
        baseline = MARGIN + max(spare, 0) / 2 + top * scale
        guide = QtGui.QColor(palette.color(QtGui.QPalette.Mid))
        accent = QtGui.QColor(palette.color(QtGui.QPalette.Link))
        ink = QtGui.QColor(palette.color(QtGui.QPalette.WindowText))
        box = QtGui.QColor(guide)
        box.setAlpha(90)
        small = painter.font()
        small.setPointSizeF(max(small.pointSizeF() * 0.85, 8))
        painter.setFont(small)
        painter.setPen(QtGui.QPen(QtGui.QBrush(guide), 1.0))
        painter.drawLine(
            QtCore.QPointF(left, baseline),
            QtCore.QPointF(left + total * scale, baseline),
        )
        for name, x, advance, lsb, rsb in rows:
            x0 = left + x * scale
            if owner.show_boxes.isChecked():
                painter.setPen(QtGui.QPen(QtGui.QBrush(box), 1.0))
                painter.drawRect(
                    QtCore.QRectF(
                        x0,
                        baseline - top * scale,
                        advance * scale,
                        (top - bottom) * scale,
                    ),
                )
            painter.save()
            painter.translate(x0, baseline)
            painter.scale(scale, -scale)
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QBrush(ink))
            painter.drawPath(owner.path(name))
            painter.restore()
            if owner.show_numbers.isChecked() and lsb is not None:
                painter.setPen(accent)
                # LSB on the first row, RSB on the second, so neighbouring numbers never touch.
                y = baseline - bottom * scale + 6
                cell = QtCore.QRectF(x0 + 2, y, advance * scale - 4, 16)
                painter.drawText(
                    cell,
                    int(QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop),
                    f"{round(lsb)}",
                )
                painter.drawText(
                    cell.translated(0, 17),
                    int(QtCore.Qt.AlignRight | QtCore.Qt.AlignTop),
                    f"{round(rsb)}",
                )


class OrderView(ProofView):
    """Complete original master columns, contour numbers, start dots and arrows."""

    def __init__(self, parent: Any = None) -> None:
        """Own only cached value geometry and safe paint callbacks."""
        QtGui.QWidget.__init__(self, parent)
        self.report, self._paint_error, self.paint_error = None, "", ""
        self.before_draw, self.on_error = None, self.report_error
        self.failure_cleanup = None
        self.setMinimumSize(560, 300)
        self.columns = []
        self.cells = []
        self.setMouseTracking(True)

    def mouseMoveEvent(self, event: Any) -> None:
        """Show the full name of the master under the pointer."""
        point = event.pos()
        for cell, name in self.cells:
            if cell.contains(point):
                set_help(self, "Contour order", f"Master {escape_help(name)}.")
                return
        self.setToolTip("")
        self.setStatusTip("")

    def paintEvent(self, event: Any) -> None:
        """Contain painter creation/draw/end failures and keep original error alias."""
        ProofView.paintEvent(self, event)
        if self.paint_error and self.failure_cleanup is not None:
            try:
                self.failure_cleanup()
            except Exception as error:  # noqa: BLE001 - contain native paint cleanup
                self.paint_error += "; cleanup: " + repr(error)
        self._paint_error = self.paint_error

    def report_error(self, text: str) -> None:
        """Report through the original owner hook without escaping into Qt."""
        self._paint_error = text
        if self.report is not None:
            self.report(f"Drawing failed: {text}")

    def draw(self, painter: Any) -> None:
        """Paint the complete original geometry, guides, labels and selectors."""
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        palette = value(self, "palette")
        painter.fillRect(value(self, "rect"), palette.color(QtGui.QPalette.Base))
        self.cells = []
        if not self.columns:
            return
        text_color = QtGui.QColor(
            palette.color(QtGui.QPalette.Active, QtGui.QPalette.WindowText),
        )  # copy: color() can alias the palette
        accent = QtGui.QColor(
            palette.color(QtGui.QPalette.Active, QtGui.QPalette.Link),
        )  # copy: color() can alias the palette
        paths = [outline_path([c[1] for c in info]) for _, info in self.columns]
        union = QtCore.QRectF()
        for path, (_, info) in zip(paths, self.columns, strict=True):
            union = union.united(path.boundingRect())
            # A contour can have a start but no drawable on-curve points.
            for _, _, (x, y), _, _ in info:
                union = union.united(QtCore.QRectF(x - 0.5, y - 0.5, 1, 1))
        label_font = QtGui.QFont(painter.font())
        label_font.setBold(True)
        painter.setFont(label_font)
        metrics = QtGui.QFontMetrics(label_font)
        heading = metrics.height() + 8
        area = value(self, "rect")
        count = len(paths)

        # Wrap when another row gives every master a larger common scale.
        def scale(cols: int) -> float:
            return min(
                (area.width() / cols - 16) / max(1, union.width()),
                (area.height() / ceil(count / cols) - heading - 16)
                / max(1, union.height()),
            )

        cols = (
            count
            if area.width() / count >= 120
            else max(range(1, count + 1), key=scale)
        )
        width, height = area.width() / cols, area.height() / ceil(count / cols)
        fit = fit_transform(union, width, height - heading, 8)
        radius = max(2, min(4.5, min(width, height - heading) / 32))
        ink = QtGui.QColor(text_color)
        ink.setAlpha(96)
        fill = QtGui.QColor(text_color)
        fill.setAlpha(28)
        for i, (master, info) in enumerate(self.columns):
            row, col = divmod(i, cols)
            left, top = col * width, row * height
            cell = QtCore.QRectF(left, top, width, height)
            self.cells.append((cell, master))
            painter.setPen(text_color)
            painter.drawText(
                QtCore.QRectF(left + 4, top, width - 8, heading),
                int(QtCore.Qt.AlignCenter),
                metrics.elidedText(
                    master, QtCore.Qt.ElideMiddle, max(0, int(width - 10))
                ),
            )
            transform = QtGui.QTransform(
                fit.m11(), 0, 0, fit.m22(), fit.dx() + left, fit.dy() + top + heading
            )
            painter.setPen(ink)
            painter.setBrush(QtGui.QBrush(fill))
            painter.drawPath(transform.map(paths[i]))
            for index, _points, start, nxt, _direction in info:
                p = transform.map(QtCore.QPointF(*start))
                q = transform.map(QtCore.QPointF(*nxt))
                self.arrow(painter, p, q, accent, radius)
                painter.setPen(QtCore.Qt.NoPen)
                painter.setBrush(QtGui.QBrush(accent))
                painter.drawEllipse(p, radius, radius)
                painter.setPen(accent)
                number = str(index + 1)
                span = metrics.boundingRect(number).width() + 4
                # Keep the number beside the start, clear of the arrowhead.
                rightward = q.x() > p.x()
                room = span + radius + 1
                on_left = p.x() + room > cell.right() or (
                    rightward and p.x() - room >= left
                )
                gap = radius + 1
                if on_left != rightward and p.x() != q.x():
                    gap += min(4 * radius, abs(q.x() - p.x()))
                x = p.x() - gap - span if on_left else p.x() + gap
                y = min(
                    cell.bottom() - heading, max(top + heading, p.y() - heading / 2)
                )
                painter.drawText(
                    QtCore.QRectF(x, y, span, heading),
                    int(QtCore.Qt.AlignCenter),
                    number,
                )
            if col:
                painter.setPen(fill)
                painter.drawLine(
                    QtCore.QPointF(left, top + 4),
                    QtCore.QPointF(left, cell.bottom() - 4),
                )

    def arrow(self, painter: Any, p: Any, q: Any, color: Any, radius: float) -> None:
        """Draw the original first-segment direction arrow in widget coordinates."""
        dx, dy = q.x() - p.x(), q.y() - p.y()
        length = (dx * dx + dy * dy) ** 0.5
        if length < 1:
            return
        ux, uy = dx / length, dy / length
        size = min(radius, length / 5)
        tip = QtCore.QPointF(p.x() + ux * 5 * size, p.y() + uy * 5 * size)
        pen = QtGui.QPen(color)
        pen.setWidthF(radius / 2)
        painter.setPen(pen)
        painter.drawLine(p, tip)
        head = QtGui.QPolygonF()
        head.append(tip)
        for side in (-1, 1):
            head.append(
                QtCore.QPointF(
                    tip.x() - size * (2 * ux + side * uy),
                    tip.y() - size * (2 * uy - side * ux),
                )
            )
        painter.setBrush(QtGui.QBrush(color))
        painter.drawPolygon(head)
