# this_file: src/fontlabapp/studios/vertical_metrics/diagram.py
# SPDX-License-Identifier: Apache-2.0
"""Diagram tab (read only): Vertical Metrics Diagram (Metrics) and Nodes Near Zones (Reports).

Diagram: one column per master draws the outlines of H, x, b and p against
that master's baseline, ascender, cap height, x-height and descender
(``FontMetrics(package, master)``; the current master is never switched).
One scale fits every master. A sample glyph that is missing, or has no layer
in a master, is listed below and left out. Drawing errors stay in the panel.

Nodes Near Zones: on-curve nodes that sit within the tolerance (1–30 units,
default 4) of a master's baseline, x-height, cap height, ascender or
descender but not on it, in the selected glyphs or all glyphs (the default
when nothing is selected). Selecting a row shows that glyph and master in
the TMetrics preview; "Select glyphs" selects the listed (or the chosen)
glyphs in the Font window of the font that was scanned.

The tab never writes the font and never opens a history step.
"""

from dataclasses import dataclass
from typing import Any

from PythonQt import QtCore, QtGui

from fontlabapp.core.scripting import (
    current_package,
    masters_api,
    names_font_window_selection,
    select_glyphs,
)
from fontlabapp.qt.help import set_help

from .._kerning import Tool
from .._kerning_ui import (
    CountText,
    Panel,
    bar_button,
    combo,
    get,
    label as text_label,
    row,
    spin,
)
from . import _shared
from ._shared import ap, fontlab

FIELDS = [
    ("Ascender", "ascender"),
    ("Cap height", "capsHeight"),
    ("x-height", "xHeight"),
    ("Descender", "descender"),
]
SAMPLE = ("H", "x", "b", "p")
LABEL_WIDTH = 84  # px: margin for the line names.
RIGHT_PAD = 16  # px after the last column.
HEAD = 22  # px: row for the master names.
FOOT = 12  # px below the lowest line.
TOP_MARGIN = 60  # units above the highest metric.
BOTTOM_MARGIN = 40  # units below the lowest metric.
FILL = 0.9  # Part of a column that the widest sample line may use.
LABEL_GAP = 16  # px between two line names in the margin.
TOLERANCE = (1, 30, 4)  # Nodes Near Zones: low, high, default (units)


class _Panel:
    """``metrics.panel.model`` as the verbatim Diagram reads it (``metrics_panel.muted``)."""

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        return getattr(_shared.backends().panel, name)


metrics_panel = _Panel()


@dataclass(frozen=True)
class Frame:
    """Map font units to widget pixels. y grows down in the widget."""

    left: float  # px: x of the first column.
    column: float  # px: width of one master column.
    scale: float  # px per unit.
    baseline: float  # px: y of the baseline.

    def x(self, index: int, units: float) -> float:
        """Pixel x of a unit offset inside column ``index``."""
        return self.left + index * self.column + units * self.scale

    def y(self, units: float) -> float:
        """Pixel y of a height in units."""
        return self.baseline - units * self.scale


def frame(
    width: float, height: float, metrics: list[dict[str, float]], sample_width: float
) -> Frame:
    """Fit all masters' metrics and the widest sample line into the widget.

    The scale is the smaller of the height fit (all lines, the baseline and
    the margins) and the width fit (``FILL`` of a column for the widest line).
    Vertical slack is split above and below.
    """
    top = max(max(values.values()) for values in metrics) + TOP_MARGIN
    bottom = min(0, *(min(values.values()) for values in metrics)) - BOTTOM_MARGIN
    column = (width - LABEL_WIDTH - RIGHT_PAD) / len(metrics)
    room = height - HEAD - FOOT
    scale = min(room / (top - bottom), column * FILL / max(sample_width, 1))
    baseline = HEAD + max(room - (top - bottom) * scale, 0) / 2 + top * scale
    return Frame(LABEL_WIDTH, column, scale, baseline)


def line_start(area: Frame, line_width: float) -> float:
    """Unit offset that centres a sample line of ``line_width`` units in a column."""
    return (area.column / area.scale - line_width) / 2


def read_metrics(package: Any, masters: list[str]) -> dict[str, dict[str, float]]:
    """{master: {attribute: value}} from FontMetrics; never switches the master."""
    found = {}
    for master in masters:
        values = ap.fontlab.FontMetrics(package, master)
        found[master] = {key: float(getattr(values, key)) for _, key in FIELDS}
    return found


def outline(layer: Any) -> Any:
    """The layer outline as one QPainterPath in font units; read in place."""
    path = QtGui.QPainterPath()
    path.setFillRule(QtCore.Qt.WindingFill)
    for shape in layer.shapes:
        part = QtGui.QPainterPath()
        for contour in shape.getContours():
            part.addPath(contour.path())
        path.addPath(shape.transform.map(part))
    return path


def collect(
    package: Any, masters: list[str]
) -> tuple[dict[str, list[tuple[str, Any, float]]], float, list[str]]:
    """Read the sample glyphs: ({master: [(name, path, advance)]}, widest line, notes)."""
    samples: dict[str, list[tuple[str, Any, float]]] = {m: [] for m in masters}
    notes: list[str] = []
    for name in SAMPLE:
        glyph = package.findName(name)
        if glyph is None or glyph.isNull:
            notes.append(f"{name}: not in this font")
            continue
        for master in masters:
            layer = glyph.findLayer(master)
            if layer is None or layer.isNull:
                notes.append(f"{name}: no layer in {master}")
                continue
            samples[master].append((name, outline(layer), float(layer.advanceWidth)))
    widest = max((sum(a for _, _, a in line) for line in samples.values()), default=0)
    return samples, widest, notes


class Diagram(QtGui.QWidget):
    """One column per master: sample outlines plus labelled metric lines."""

    def __init__(self, owner: Any) -> None:
        """Keep the owner panel, which holds the data to draw."""
        QtGui.QWidget.__init__(self)
        self.owner = owner
        self.ruler = LABEL_WIDTH
        self.paint_error = ""

    def fit_columns(self) -> None:
        """Reserve room for each full master name and a ruler beside its outlines."""
        metrics = QtGui.QFontMetrics(get(self.font))
        longest = max(
            (metrics.boundingRect(m).width() for m in self.owner.masters), default=0
        )
        self.ruler = max(120, metrics.boundingRect("Descender −32768").width() + 24)
        self.setMinimumSize(
            len(self.owner.masters) * max(longest + 24, self.ruler + 200), 168
        )
        self.update()

    def paintEvent(self, event: Any) -> None:
        """Draw. An error is kept, never raised; the painter always ends."""
        painter = QtGui.QPainter(self)
        try:
            self.draw(painter, get(self.width), get(self.height))
            self.paint_error = ""
        except Exception as error:  # noqa: BLE001 - an error escaping paint can crash FontLab
            self.paint_error = repr(error)
        finally:
            painter.end()

    def draw(self, painter: Any, width: float, height: float) -> None:
        """Paint the background, then every master column."""
        owner = self.owner
        palette = get(self.palette)
        painter.fillRect(
            QtCore.QRectF(0, 0, width, height), palette.color(QtGui.QPalette.Base)
        )
        masters = [m for m in owner.masters if m in owner.metrics]
        if not masters:
            painter.setPen(QtGui.QColor(metrics_panel.muted(self)))
            painter.drawText(
                QtCore.QRectF(0, 0, width, height),
                int(QtCore.Qt.AlignCenter),
                "No metrics to show.",
            )
            return
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        # Keep one scale across all columns, excluding each column's ruler.
        column = width / len(masters)
        area = frame(
            width - len(masters) * self.ruler + LABEL_WIDTH,
            height,
            [owner.metrics[m] for m in masters],
            owner.sample_width,
        )
        ink = QtGui.QColor(palette.color(QtGui.QPalette.WindowText))
        guide = QtGui.QColor(palette.color(QtGui.QPalette.Mid))
        small = painter.font()
        small.setPointSizeF(max(small.pointSizeF() * 0.85, 8))
        painter.setFont(small)
        for index, master in enumerate(masters):
            painter.save()
            try:
                painter.translate(index * column, 0)
                self.draw_column(painter, area, column, master, ink, guide)
            finally:
                painter.restore()

    def draw_column(
        self,
        painter: Any,
        area: Frame,
        column: float,
        master: str,
        ink: Any,
        guide: Any,
    ) -> None:
        """Connect each label to its exact metric, even when two guides coincide."""
        values = self.owner.metrics[master]
        left = self.ruler
        painter.setPen(ink)
        painter.drawText(
            QtCore.QRectF(0, 0, column, HEAD), int(QtCore.Qt.AlignCenter), master
        )
        lines = [("Baseline", 0.0)] + [(label, values[key]) for label, key in FIELDS]
        lines.sort(key=lambda pair: -pair[1])
        ys = [area.y(units) for _, units in lines]
        centers = masters_api().spread(
            [max(HEAD + LABEL_GAP / 2, y) for y in ys], LABEL_GAP
        )
        for (label, units), y, center in zip(lines, ys, centers, strict=True):
            painter.setPen(QtGui.QPen(QtGui.QBrush(guide), 1.0))
            start = QtCore.QPointF(left, y)
            painter.drawLine(start, QtCore.QPointF(column - 6, y))
            painter.drawLine(QtCore.QPointF(left - 14, center), start)
            painter.setPen(ink)
            painter.drawText(
                QtCore.QRectF(0, center - LABEL_GAP / 2, left - 18, LABEL_GAP),
                int(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter),
                f"{label} {units:g}",
            )
        line = self.owner.samples.get(master, [])
        pen = line_start(area, sum(advance for _, _, advance in line))
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(QtGui.QBrush(ink))
        for _, path, advance in line:
            painter.save()
            painter.translate(left + pen * area.scale, area.baseline)
            painter.scale(area.scale, -area.scale)
            painter.drawPath(path)
            painter.restore()
            pen += advance


def master_metrics(package: Any, master: Any) -> Any:
    """[(label, y)] vertical metrics of one master."""
    m = fontlab.FontMetrics(package, master)
    return [
        ("baseline", 0.0),
        ("x-height", m.xHeight),
        ("cap height", m.capsHeight),
        ("ascender", m.ascender),
        ("descender", m.descender),
    ]


def on_curve_points(layer: Any) -> Any:
    """[(x, y)] of the layer's own on-curve nodes with each shape's transform applied."""
    points = []
    for shape in layer.shapes:
        if shape.shapeData is not None and shape.shapeData.componentGlyph:
            continue
        transform = shape.transform
        for contour in shape.getContours():
            for node in contour.nodes():
                if node.isOn():
                    p = transform.map(QtCore.QPointF(node.x, node.y))
                    points.append((p.x(), p.y()))
    return points


def near_misses(points: Any, metrics: Any, tolerance: Any) -> Any:
    """[(label, metric y, node x, node y)] for points with 0 < |y - metric| <= tolerance."""
    out = []
    for x, y in points:
        for label, value in metrics:
            delta = y - value
            if 0 < abs(delta) <= tolerance:
                out.append((label, value, x, y))
    return out


def scan(package: Any, names: Any, tolerance: Any) -> Any:
    """[(glyph, master, metric label, metric y, node x, node y)]."""
    masters = list(package.masters)
    metrics = {m: master_metrics(package, m) for m in masters}
    rows = []
    for name in names:
        glyph = package.findName(name)
        if glyph is None:
            continue
        for master in masters:
            layer = glyph.findLayer(master)
            if layer is None:
                continue
            rows.extend(
                (name, master, *hit)
                for hit in near_misses(
                    on_curve_points(layer), metrics[master], tolerance
                )
            )
    return rows


class DiagramPanel(Panel):
    """Vertical Metrics Diagram with Nodes Near Zones below; read only."""

    BAR_STATUS = QUIET_SUBTITLE = True

    def __init__(self, tool: Tool) -> None:
        super().__init__(tool)
        self.masters: list[str] = []
        self.metrics: dict[str, dict[str, float]] = {}
        self.samples: dict[str, list] = {}
        self.sample_width = 0.0
        self.diagram = Diagram(self)
        self.scroll = QtGui.QScrollArea(self.widget)
        self.scroll.setMinimumHeight(192)
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.diagram)
        set_help(
            self.scroll,
            "Master columns",
            "Scroll to compare the remaining masters at the same scale.",
        )
        self.layout.addWidget(self.scroll, 2)
        self.notes = text_label(self.widget, self.layout)
        set_help(
            self.diagram,
            "Master comparison",
            "Compares H, x, b and p against each master’s metrics at the same scale.",
        )
        filters = QtGui.QHBoxLayout()
        self.layout.addLayout(filters)
        self.scope = combo(
            self.widget,
            ["Selected glyphs", "All glyphs"],
            self.contain(self.rescan),
        )
        row(
            self.widget,
            self.page.inputs,
            "Glyphs",
            self.scope,
            "Checks the Font window selection or the whole font in every master. "
            "Each scan uses all glyphs if the selection is empty.",
        )
        self.tolerance = spin(
            self.widget,
            *TOLERANCE,
            suffix=" units",
            slot=self.contain(self.rescan),
        )
        row(
            self.widget,
            filters,
            "Within",
            self.tolerance,
            "Lists on-curve nodes up to this many font units above or below a metric line. "
            "Skips components and nodes exactly on the line.",
        )
        self.grid = _shared.MasterTable(self.widget, self.layout, ["Glyph · master", "Metric", "Node", "y", "Off by"],
                                        chosen=self.contain(self.show_row))  # fmt: skip
        tool.shell.connect(
            self.grid.view.cellDoubleClicked, self.contain(self.select_hit)
        )
        set_help(
            self.grid.view,
            "Nodes near metric lines",
            "Double-click to select one glyph in the Font window. Off by is the vertical distance "
            "in font units, positive above the line and negative below.",
        )
        self.status = CountText(self)
        self.page.inputs.addStretch(1)
        filters.addStretch(1)
        self.select_button = bar_button(
            self.widget,
            "Select glyphs",
            self.contain(self.select_rows),
            "Selects the highlighted glyphs in the Font window. With no rows highlighted, "
            "selects every listed glyph.",
        )
        self.rows: list[tuple] = []
        self.package_id: int | None = None
        self.preview_id: int | None = None
        # A full reload would discard edits in the other tabs.
        tool.shell.set_actions(
            self.widget,
            refresh=self.reload_view,
            more=[self.select_button],
            primary=self.select_button,
        )

    def own_text(self) -> str:
        return self.status.text() or self.subtitle.text()

    def clear(self) -> None:
        self.masters, self.metrics, self.samples, self.sample_width = [], {}, {}, 0.0
        self.rows, self.package_id = [], None
        self.status.setText("")
        self.notes.setText("")
        self.grid.set_rows([])
        self.select_button.setEnabled(False)
        self.diagram.update()

    def refresh(self) -> None:
        self.clear()
        package = current_package() if self.tool.package is not None else None
        if package is None:
            self.subtitle.setText("Open a font first.")
            self.status.setText("")
            return
        self.masters = list(package.masters)
        self.metrics = read_metrics(package, self.masters)
        self.samples, self.sample_width, notes = collect(package, self.masters)
        self.diagram.fit_columns()
        found = sum(
            1 for name in SAMPLE if not any(n.startswith(f"{name}: not") for n in notes)
        )
        self.subtitle.setText(
            f"{_shared.plural(len(self.masters), 'master')} · "
            f"{found} of {len(SAMPLE)} sample glyphs"
        )
        if self.preview_id is None:
            self.preview_id = self.tool.package.id
        if self.preview_id != package.id:
            notes.insert(
                0,
                "Diagram and nodes follow the active font. Preview and edits stay with the original font.",
            )
        self.notes.setText(" · ".join(notes))
        self.rescan(package)

    def names(self) -> list[str]:
        if get(self.scope.currentIndex) == 0:
            selected = names_font_window_selection()
            if selected:
                return selected
        return [
            g.name for g in fontlab.CurrentFont().glyphs
        ]  # the original's All glyphs

    def rescan(self, package: Any = None) -> None:
        """Nodes Near Zones: scan the chosen glyphs of the current font."""
        if package is None:
            package = current_package() if self.tool.package is not None else None
            if package is None or package.id != self.package_id:
                self.refresh()
                return
        self.rows, self.package_id = [], None
        self.select_button.setEnabled(False)
        self.grid.set_rows([])
        names = self.names()
        tolerance = get(self.tolerance.value)
        result = scan(package, names, tolerance)
        active = current_package()
        if active is None or active.id != package.id:
            raise ValueError("The active font changed. Refresh the report.")
        glyphs = sorted({r[0] for r in result})
        self.grid.set_rows([(f"{name} · {master}", f"{text} {value:g}", f"{x:g}, {y:g}", f"{y:g}", f"{y - value:+g}")
                            for name, master, text, value, x, y in result],
                           keys=[f"{r[0]}\t{r[1]}" for r in result])  # fmt: skip
        # The two reds of the metrics preview, for a light and a dark theme.
        base = get(self.grid.view.palette).color(QtGui.QPalette.Base)
        dark = base.lightness() < 128
        alert = QtGui.QBrush(QtGui.QColor("#ff8585" if dark else "#d04040"))
        for index in range(len(result)):
            self.grid.view.item(index, 4).setForeground(alert)
        self.rows, self.package_id = result, package.id
        self.select_button.setEnabled(bool(result))
        self.status.setText(f"{_shared.plural(len(names), 'glyph')} × {_shared.plural(len(package.masters), 'master')} checked · "
                            f"{len(result)} near miss"
                            f"{'es' if len(result) != 1 else ''} in {_shared.plural(len(glyphs), 'glyph')}")  # fmt: skip

    def show_row(self, key: str) -> None:
        name, master = key.split("\t")
        preview = self.tool.preview
        if preview is not None and self.preview_id == self.package_id:
            preview.set_text(f"/{name}")
            preview.set_layer(master)

    def select_hit(self, row: int, column: int) -> None:
        item = self.grid.view.item(row, column)
        self.select_rows([int(item.data(QtCore.Qt.UserRole))])

    def select_rows(self, rows: list[int] | None = None) -> None:
        """Select the listed glyphs (or the chosen rows) only in the font that produced them."""
        if self.package_id is None:
            raise ValueError("Refresh the report before selecting glyphs.")
        package = current_package()
        if package is None or package.id != self.package_id:
            raise ValueError("The active font changed. Refresh the report.")
        rows = (
            rows
            if rows is not None
            else (self.grid.selected() or list(range(len(self.rows))))
        )
        names = list(
            dict.fromkeys(self.rows[r][0] for r in rows if 0 <= r < len(self.rows))
        )
        selected = select_glyphs(names, package_id=self.package_id)
        self.tool.say(f"Selected {_shared.plural(len(selected), 'glyph')}")


__all__ = ["FIELDS", "SAMPLE", "Diagram", "DiagramPanel", "Frame", "collect", "frame", "line_start",
           "master_metrics", "near_misses", "on_curve_points", "outline", "read_metrics", "scan"]  # fmt: skip
