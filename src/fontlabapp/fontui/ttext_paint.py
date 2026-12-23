# this_file: src/fontlabapp/fontui/ttext_paint.py
# SPDX-License-Identifier: Apache-2.0
"""Drawing of TText: one glyph with details, or lines of glyph layers.

What: ``paint(owner, canvas)`` draws the current mode of a ``TText`` with its
``TextStyle``. The same style fields act in both modes; points, handles and
anchors use the drawing functions of ``fontlabapp.fontui.tglyph``.
Why: the widget module holds input and state only.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from PythonQt import QtCore, QtGui

from fontlabapp.qt.properties import value as _value

from . import tglyph
from ._canvas_palette import _canvas_colors, _paint_hint
from .model import partition_paths
from .tglyph_model import View

__all__ = ["paint"]

COLORS = {
    **tglyph.COLORS,
    "glyph": "#000000",
    "line": "#d8d8d8",
    "kern_negative": "#d04040",
    "kern_positive": "#40a040",
    "guides": "#20a0c0",
}
_DARK_ONLY = {"line": "#4a4d54", "guides": "#4fc3dc", "guide": "#5a5e66"}
#: One colour for each master or contour; readable on white and on dark grey.
_SERIES = (
    "#3b82d6",
    "#d9622b",
    "#2f9e58",
    "#b04cc4",
    "#c79a1c",
    "#1fa3a3",
    "#d6457a",
    "#7a7fd9",
)
KERN_MARK = 3.0  # px
LABEL_ROOM = 4.0  # px


def _colors(canvas: Any) -> dict[str, str]:
    colors = _canvas_colors(canvas, {k: v for k, v in COLORS.items() if k in _KNOWN})
    dark = QtGui.QColor(colors["background"]).lightness() < 128
    for key in ("line", "guides"):
        colors[key] = _DARK_ONLY[key] if dark else COLORS[key]
    if dark:
        colors["guide"] = _DARK_ONLY["guide"]
    return colors


_KNOWN = frozenset(COLORS) - {"line", "guides"}


def paint(owner: Any, canvas: Any) -> None:
    """Draw ``owner`` on ``canvas``; an error goes to its status line, never to Qt."""
    painter = None
    try:
        painter = QtGui.QPainter(canvas)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        colors = _colors(canvas)
        painter.fillRect(_value(canvas, "rect"), QtGui.QColor(colors["background"]))
        if owner.mode == "glyph":
            _paint_glyph(painter, owner, canvas, colors)
        elif owner.lines_model.placed:
            _paint_lines(painter, owner, canvas, colors)
        elif not owner.lines_model.text.strip():
            _paint_hint(painter, canvas, owner.empty_hint, colors)
    except Exception as error:  # noqa: BLE001 - a paint event must not raise
        owner.fail(error)
    finally:
        if painter is not None:
            painter.end()


def _dashed(color: str) -> Any:
    pen = tglyph._pen(color)
    pen.setStyle(QtCore.Qt.DashLine)
    return pen


def _metric_lines(painter: Any, metrics: Any, view: View, width: float, colors: Any) -> None:
    for label, y in metrics.lines():
        painter.setPen(_dashed(colors["baseline" if label == "baseline" else "line"]))
        level = round(view.dy - y * view.scale) + 0.5
        painter.drawLine(QtCore.QLineF(0.0, level, width, level))


def _fill(style: Any, colors: dict[str, str]) -> Any:
    """The brush of a glyph, or None for no fill."""
    if style.fill == "none":
        return None
    color = QtGui.QColor(colors["glyph"])
    if style.fill == "tint":
        color.setAlphaF(style.opacity)
    return QtGui.QBrush(color)


def _series(index: int) -> str:
    return _SERIES[index % len(_SERIES)]


# --- one glyph ---------------------------------------------------------------------------
def _paint_glyph(painter: Any, owner: Any, canvas: Any, colors: dict[str, str]) -> None:
    model, style = owner.model, owner.style
    data = model.data
    if data is None:
        hint = model.status if model.name else owner.glyph_hint
        _paint_hint(painter, canvas, hint, colors)
        return
    if style.labels and style.metrics:
        tglyph._paint_metrics(painter, model, canvas, colors)
    elif style.metrics:
        _metric_lines(painter, model.metrics, model.view, _value(canvas, "width"), colors)
    if style.sidebearings and not (style.labels and style.metrics):
        for x in (0.0, data.width):
            _advance_line(painter, model.view.to_screen(x, 0)[0], 0, _value(canvas, "height"), colors)
    if style.guides:
        _paint_guides(
            painter, owner.guides_of(data.layer, data.name), model.view, canvas, colors
        )
    if owner.overlay is not None:
        tglyph._paint_contours(
            painter, model.view, owner.overlay.contours, None, colors["overlay"]
        )
    _paint_data(painter, owner, data, model.view, style, colors)
    if style.nodes or style.handles:
        _paint_points(painter, model, style, colors)
    if style.anchors:
        tglyph._paint_anchors(painter, model, canvas, colors)
    tglyph._paint_highlights(painter, model, owner.highlights, colors)
    tglyph._paint_band(painter, owner.editor.band, colors)
    tglyph._paint_pending(painter, model.view, owner.editor.pending, colors)


def _paint_data(
    painter: Any, owner: Any, data: Any, view: View, style: Any, colors: dict[str, str]
) -> None:
    """Fill and outline of a glyph from its points, components included."""
    shapes = [c for item in data.components for c in item.contours]
    contours = [*data.contours, *shapes]
    brush = _fill(style, colors)
    closed = [c for c in contours if c.closed]
    if brush is not None and closed:
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(brush)
        painter.drawPath(tglyph._path(view, closed))
    painter.setBrush(tglyph._brush(None))
    if style.outline == "contour":
        for index, contour in enumerate(contours):
            painter.setPen(tglyph._pen(_series(index), 1.5))
            painter.drawPath(tglyph._path(view, [contour]))
        return
    if style.outline == "none":
        painter.setPen(tglyph._pen(colors["glyph"]))  # an open contour has no fill
        opened = [c for c in contours if not c.closed]
        if opened:
            painter.drawPath(tglyph._path(view, opened))
        return
    color = (
        _series(owner.layer_index(data.layer))
        if style.outline == "master"
        else colors["outline"]
    )
    painter.setPen(tglyph._pen(color, 1.5 if style.outline == "master" else 1.0))
    painter.drawPath(tglyph._path(view, data.contours))
    if shapes:
        same = style.outline == "same"
        painter.setPen(tglyph._pen(colors["component"] if same else color))
        painter.drawPath(tglyph._path(view, shapes))


def _paint_points(painter: Any, model: Any, style: Any, colors: dict[str, str]) -> None:
    """Nodes with handles, or nodes alone (``handles`` off hides off-curve points)."""
    if style.handles:
        tglyph._paint_points(painter, model, colors)
        return
    size = tglyph.POINT_SIZE
    for c, contour in enumerate(model.data.contours):
        for i, point in enumerate(contour.points):
            if not point.on_curve:
                continue
            x, y = model.view.to_screen(point.x, point.y)
            color = colors["selected" if (c, i) in model.selection else "on_curve"]
            painter.setPen(tglyph._pen(color))
            painter.setBrush(tglyph._brush(color))
            box = QtCore.QRectF(x - size / 2, y - size / 2, size, size)
            painter.drawEllipse(box) if point.smooth else painter.drawRect(box)


def _paint_guides(
    painter: Any, guides: Any, view: View, canvas: Any, colors: dict[str, str]
) -> None:
    from math import cos, radians, sin

    painter.setPen(_dashed(colors["guides"]))
    far = float(_value(canvas, "width") + _value(canvas, "height"))
    for x, y, angle in guides:
        px, py = view.to_screen(x, y)
        dx, dy = cos(radians(angle)) * far, -sin(radians(angle)) * far
        painter.drawLine(QtCore.QLineF(px - dx, py - dy, px + dx, py + dy))


def _advance_line(painter: Any, x: float, top: float, bottom: float, colors: Any) -> None:
    painter.setPen(tglyph._pen(colors["line"]))
    x = round(x) + 0.5
    painter.drawLine(QtCore.QLineF(x, top, x, bottom))


# --- lines -------------------------------------------------------------------------------
def _paint_lines(painter: Any, owner: Any, canvas: Any, colors: dict[str, str]) -> None:
    model, layout, style = owner.lines_model, owner.text_layout, owner.style
    metrics, scale, height = model.metrics, layout.scale, _value(canvas, "height")
    up, down = metrics.top * scale, metrics.bottom * scale
    shown = [
        (index, item, x, y)
        for index, (item, (x, y)) in enumerate(
            zip(model.placed, layout.origins, strict=True)
        )
        if y - up * 1.5 < height
        and y - down * 2 > 0
        and x < _value(canvas, "width")
        and x + max(item.cell.width, item.span) * scale > -scale * metrics.upm
    ]
    if style.metrics:
        for baseline in layout.baselines:
            if baseline - up < height and baseline - down > 0:
                _metric_lines(
                    painter, metrics, View(scale, 0.0, baseline), _value(canvas, "width"), colors
                )
    if model.selected is not None:
        for index, item, x, y in shown:
            if index == model.selected and owner.shows_selection:
                box = QtCore.QRectF(x, y - up, item.cell.width * scale, up - down)
                tint = QtGui.QColor(colors["selection_background"])
                tint.setAlphaF(0.35)
                painter.fillRect(box, tint)
    if style.sidebearings:
        for _, item, x, y in shown:
            for edge in (x, x + item.cell.width * scale):
                _advance_line(painter, edge, y - up, y - down, colors)
    brush = _fill(style, colors)
    for _, item, x, y in shown:
        _paint_item(painter, owner, item, x, y, brush, canvas, colors)
    if style.kerning:
        for _, item, x, y in shown:
            if item.cell.kern:
                _paint_kern(painter, item, x, y, scale, colors)
    if style.labels:
        _paint_line_labels(painter, model, layout, canvas, colors)


def _paint_kern(
    painter: Any, item: Any, x: float, y: float, scale: float, colors: dict[str, str]
) -> None:
    start, span = x + item.cell.width * scale, item.cell.kern * scale
    color = colors["kern_negative" if span < 0 else "kern_positive"]
    box = QtCore.QRectF(min(start, start + span), y + 2, abs(span), KERN_MARK)
    painter.fillRect(box, QtGui.QColor(color))


def _paint_line_labels(
    painter: Any, model: Any, layout: Any, canvas: Any, colors: dict[str, str]
) -> None:
    """The label of a line (its master, unless the script gave one) above the first row."""
    painter.setPen(tglyph._pen(colors["baseline"]))
    seen: set[int] = set()
    for line, baseline in zip(layout.row_lines, layout.baselines, strict=True):
        source = model.lines[line]
        text = source.label or source.layer or ""
        if text and line not in seen:
            font = tglyph._font_metrics(canvas)
            wide = (getattr(font, "width", None) or font.horizontalAdvance)(text)
            painter.drawText(
                QtCore.QPointF(_value(canvas, "width") - wide - LABEL_ROOM, baseline - LABEL_ROOM),
                text,
            )
        seen.add(line)


def _paint_item(
    painter: Any,
    owner: Any,
    item: Any,
    x: float,
    y: float,
    brush: Any,
    canvas: Any,
    colors: dict[str, str],
) -> None:
    scale, style, cell = owner.text_layout.scale, owner.style, item.cell
    view = View(scale, x + cell.x_offset * scale, y - cell.y_offset * scale)
    if style.guides:
        _paint_guides(painter, owner.guides_of(*item.key), view, canvas, colors)
    paths = owner.paths_of(item)
    if paths is None:
        painter.setPen(tglyph._pen(colors["missing"]))
        metrics = owner.lines_model.metrics
        top = y - metrics.top * scale
        box = QtCore.QRectF(
            x, top, max(cell.width * scale, 1.0), (metrics.top - metrics.bottom) * scale
        )
        painter.drawRect(box)
        painter.drawText(box, QtCore.Qt.AlignCenter, cell.name)
        return
    data = owner.points_of(item) if style.needs_points else None
    if data is not None and style.outline == "contour":
        _paint_data(painter, owner, data, view, style, colors)
    else:
        _paint_paths(painter, owner, item, view, paths, brush, colors)
    if data is None:
        return
    shim = SimpleNamespace(
        view=view, data=data, selection=(), metrics=owner.lines_model.metrics
    )
    if style.nodes or style.handles:
        _paint_points(painter, shim, style, colors)
    if style.anchors and style.labels:
        tglyph._paint_anchors(painter, shim, canvas, colors)
    elif style.anchors:
        painter.setPen(tglyph._pen(colors["anchor"]))
        size = tglyph.HANDLE_SIZE
        for anchor in data.anchors:
            ax, ay = view.to_screen(anchor.x, anchor.y)
            painter.drawLine(QtCore.QLineF(ax - size, ay, ax + size, ay))
            painter.drawLine(QtCore.QLineF(ax, ay - size, ax, ay + size))


def _paint_paths(
    painter: Any,
    owner: Any,
    item: Any,
    view: View,
    paths: Any,
    brush: Any,
    colors: dict[str, str],
) -> None:
    """Draw the remembered paths of a glyph; the painter scales them."""
    style = owner.style
    outline = style.outline
    color = (
        _series(owner.layer_index(item.layer))
        if outline == "master"
        else colors["outline"]
    )
    painter.save()
    try:
        painter.translate(view.dx, view.dy)
        painter.scale(view.scale, -view.scale)
        width = (1.5 if outline == "master" else 1.0) / view.scale
        for path, filled in paths:
            painter.setBrush(brush if filled and brush is not None else QtGui.QBrush())
            if outline == "none" and filled:
                painter.setPen(QtCore.Qt.NoPen)
            else:
                painter.setPen(tglyph._pen(color, width))
            painter.drawPath(path)
    finally:
        painter.restore()


def make_paths(shape: Any) -> list[tuple[Any, bool]]:
    """``(path, filled)`` of an outline in font units; open contours are not filled."""
    from fontTools.pens.qtPen import QtPen
    from fontTools.pens.recordingPen import replayRecording

    closed, opened = partition_paths(shape.recording)
    paths = []
    for recording, filled in ((closed, True), (opened, False)):
        if recording:
            path = QtGui.QPainterPath()
            path.setFillRule(QtCore.Qt.WindingFill)
            replayRecording(recording, QtPen(None, path=path))
            paths.append((path, filled))
    return paths
