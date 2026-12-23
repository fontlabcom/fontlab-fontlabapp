# this_file: src/fontlabapp/features/identity_tools/feature_explorer/alternate_preview.py
# SPDX-License-Identifier: Apache-2.0
"""Compare the base and its alternates at the same scale within each master.

What it does:
    Run with a font active. All original controls use the shared fly panel lifecycle.
    Feature data is font-wide; reopen after switching fonts or changing source.

How it works:
    Match the complete base-plus-dot prefix, then draw existing alternates
    with their transformed outlines. Each master row uses a common scale for
    comparison.

Why this design:
    Naming identifies candidate alternates without claiming that a feature
    rule selects them during shaping.

How to use:
    Run Features > Alternate Preview. Enter an existing base name, choose the
    master scope and scroll through all displayed rows. Reopen after changing
    the bound font.

Benefit:
    Compare alternate proportions and master differences without generating a
    font or changing glyphs.
"""

from typing import Any

from fontlabapp.features.identity_tools import prepare
from fontlabapp.qt.help import set_help
from fontlabapp.qt.properties import value
import fontlabapp as ap
from fontlabapp.core.scripting import (
    features_dialog_type,
    names_selected_names,
)


qt = ap._native("PythonQt")

fontlab = ap._native("fontlab")
QtCore, QtGui = (qt.QtCore, qt.QtGui)
FeaturesDialog = features_dialog_type()
TITLE = "Alternate Glyph Proof"
KEY = "features_alternate_preview"
SUBTITLE = "Compare the base and its alternates at the same scale within each master."
ACTION = "Refresh proof"


def layer_path(layer: Any) -> Any:
    """The layer's outline as one QPainterPath in font units (y up), components placed."""
    path = QtGui.QPainterPath()
    path.setFillRule(QtCore.Qt.WindingFill)
    for shape in layer.shapes:
        for part in (shape.closedPath, shape.openedPath):
            if part is not None and (not part.isEmpty()):
                path.addPath(shape.transform.map(part))
    return path


def run(names: list[str], base: str) -> list[str]:
    """Return the existing base first, followed by sorted dot-suffixed alternates.

    Match complete base-plus-dot prefixes so a and a-cy remain distinct.
    Input names come from the active font; this does not inspect feature rules
    or imply the alternates participate in shaping.
    """
    return ([base] if base in names else []) + sorted(
        name for name in names if name.startswith(base + ".")
    )


class Proof(QtGui.QWidget):
    def __init__(self, owner: Any) -> None:
        """Initialize this owned tool and preserve its original controls."""
        QtGui.QWidget.__init__(self, owner)
        self.owner = owner
        self._error = ""

    def fit_height(self) -> None:
        """Keep all master rows in reach when the width changes."""
        columns = max(1, int(value(self, "width") / 150))
        strips = (len(self.owner.preview_names) + columns - 1) // columns
        self.setMinimumHeight(
            len(self.owner.chosen_masters) * strips * 200 if strips else 70
        )

    def resizeEvent(self, event: Any) -> None:
        if hasattr(self.owner, "preview_names"):
            self.fit_height()

    def paintEvent(self, event: Any) -> None:
        """Contain painting errors and always release the active painter."""
        painter = QtGui.QPainter(self)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            self.draw_proof(painter)
        except Exception as error:  # noqa: BLE001 - contain native painter failures
            self._error = str(error)
            self.owner.status.setText("Proof error: " + self._error)
        finally:
            painter.end()

    def draw_proof(self, painter: Any) -> None:
        """Paint each master row with one scale and wrapped alternate columns."""
        owner = self.owner
        names = getattr(owner, "preview_names", [])
        masters = getattr(owner, "chosen_masters", [])
        text_color = QtGui.QColor(
            value(self, "palette").color(QtGui.QPalette.WindowText)
        )
        painter.setPen(text_color)
        if not names:
            painter.drawText(
                20, 45, "Enter an existing base glyph name to see its alternates."
            )
            return
        owner.ensure_font()
        width = value(self, "width")
        columns = max(1, int(width / 150))
        strips = (len(names) + columns - 1) // columns
        cell_width = width / min(columns, len(names))
        for master_index, master in enumerate(masters):
            layers = []
            for name in names:
                glyph = owner.package.findName(name)
                layer = glyph.findLayer(master) if glyph is not None else None
                layers.append(
                    layer if layer is not None and (not layer.isNull) else None
                )
            boxes = [layer.boundingBox for layer in layers if layer is not None]
            low = min([box.y() for box in boxes] + [0])
            high = max([box.y() + box.height() for box in boxes] + [1])
            widest = max([box.width() for box in boxes] + [1])
            scale = min((cell_width - 24) / max(1, widest), 130 / max(1, high - low))
            for index, (name, layer) in enumerate(zip(names, layers, strict=False)):
                x = index % columns * cell_width
                y = (master_index * strips + index // columns) * 200
                painter.setPen(text_color)
                painter.drawText(int(x + 10), int(y + 18), master)
                label = QtGui.QFontMetrics(value(self, "font")).elidedText(
                    name, QtCore.Qt.ElideRight, int(cell_width - 20)
                )
                painter.drawText(int(x + 10), int(y + 190), label)
                if layer is None:
                    painter.drawText(int(x + 10), int(y + 90), "Missing layer")
                    continue
                path = layer_path(layer)
                box = layer.boundingBox
                transform = QtGui.QTransform(
                    scale,
                    0,
                    0,
                    -scale,
                    x + (cell_width - box.width() * scale) / 2 - box.x() * scale,
                    y + 35 + high * scale,
                )
                painter.fillPath(transform.map(path), QtGui.QBrush(text_color))


class Dialog(FeaturesDialog):
    uses_page = True

    def __init__(self, parent: Any = None) -> None:
        """Initialize this owned tool and preserve its original controls."""
        super().__init__(parent, title=TITLE, subtitle=SUBTITLE, key=KEY)

    def setup(self) -> None:
        """Build the original controls inside the shared owned panel."""
        root = prepare(
            self, ACTION, "Redraws the base and its alternates for the chosen masters."
        )
        form = QtGui.QGridLayout()
        self.base = QtGui.QLineEdit()
        self.scope = QtGui.QComboBox()
        self.masters = list(self.package.masters) if self.package else []
        self.scope.addItem(
            "Current master (" + (self.package.master if self.package else "none") + ")"
        )
        self.scope.addItem(f"All masters ({len(self.masters)})")
        form.addWidget(QtGui.QLabel("Base glyph"), 0, 0)
        form.addWidget(self.base, 0, 1)
        form.addWidget(QtGui.QLabel("Masters"), 0, 2)
        form.addWidget(self.scope, 0, 3)
        root.addLayout(form)
        self.scroll_area = QtGui.QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QtGui.QFrame.NoFrame)
        self.canvas = Proof(self)
        self.scroll_area.setWidget(self.canvas)
        root.addWidget(self.scroll_area, 1)
        set_help(
            self.base,
            "Base glyph",
            "Starts with the first selected glyph’s base name. Enter a name such as A to see it alongside A.sc, A.alt and other suffixed forms.",
        )
        set_help(
            self.scope,
            "Masters",
            "Compares alternates in the current master or in all masters. Each master uses its own scale.",
        )
        set_help(
            self.canvas,
            "Alternate outlines",
            "Compares glyphs by name, regardless of which OpenType features use them. Scroll to see additional rows.",
        )
        self.preview_names = []
        self.chosen_masters = []
        self._connect(self.base.textChanged, lambda *a: self.refresh())
        self._connect(self.scope.currentIndexChanged, lambda *a: self.refresh())
        if self.package is not None:
            selected = names_selected_names()
            if selected:
                name = selected[0]
                self.base.setText(name[:1] + name[1:].partition(".")[0])

    def refresh(self) -> None:
        """Rebuild the complete visible preview; invalidate it on failure."""
        self._preview_valid = False
        self.apply_button.setEnabled(False)
        if self.package is not None:
            self.ensure_font()
            self.scope.setItemText(0, f"Current master ({self.package.master})")
        self.preview_names = (
            run(self.names, self.base.text.strip()) if self.base.text.strip() else []
        )
        self.chosen_masters = (
            ([self.package.master] if self.scope.currentIndex == 0 else self.masters)
            if self.package
            else []
        )
        self.canvas.fit_height()
        self.canvas._error = ""
        self.canvas.update()
        self.apply_button.setEnabled(bool(self.preview_names))
        self.status.setText(
            f"Glyphs: {len(self.preview_names)} · Masters: {len(self.chosen_masters)}"
            if self.preview_names
            else ""
        )
        self._preview_valid = True

    def reload(self) -> None:
        """Reread available names and masters from the original active font."""
        self.ensure_font()
        self.names = sorted(g.name for g in fontlab.CurrentFont().glyphs)
        self.masters = list(self.package.masters)
        self.scope.setItemText(1, f"All masters ({len(self.masters)})")
        self.refresh()
        self.last_result = {"names": self.preview_names, "masters": self.chosen_masters}

    def proof_text(self) -> str:
        """Show this base and its exact suffixed alternatives."""
        return "".join("/" + name for name in self.preview_names)

    def apply(self) -> None:
        """Perform the selected original tool action on its valid preview."""
        self.ensure_preview()
        self.refresh()
        self.last_result = {"names": self.preview_names, "masters": self.chosen_masters}


def main() -> Any:
    """Open the studio at this tool."""
    from fontlabapp.studios.feature_explorer.app import show

    return show(tab="Alternate Preview")
