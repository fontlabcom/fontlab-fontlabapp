# this_file: src/fontlabapp/fontui/ttext.py
# SPDX-License-Identifier: Apache-2.0
"""TText: the one preview for scripts. A glyph with details, a line, or many lines.

What: two modes in one frameless canvas.
- Glyph: ``load(name, layer)`` shows one glyph layer with everything ``TGlyph``
  can do: zoom, pan, point selection, highlights, an overlay and, with
  ``read_only=False``, editing.
- Text: ``set_text``, ``set_lines`` or ``set_masters`` show lines of glyph
  layers. Each line has a master; ``/name@Master`` takes one glyph from
  another. The text is as large as the pane allows and grows with it.
``set_style`` chooses fill, outline, nodes, handles, anchors, guides, metric
lines, sidebearings, kerning marks and labels. Each mode keeps its own style.
Double-click a glyph in the text to see it alone; Escape goes back.
The widget follows changes and Undo in FontLab.
Use: ``fontlabapp.fontui.text_view(font, parent, text="Hamburg")``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from typing import Any

from PythonQt import QtCore, QtGui

from fontlabapp.qt.help import set_help
from fontlabapp.qt.properties import value as _value

from . import ttext_paint
from ._canvas_palette import _quiet_label
from .hinting import package_of
from .tglyph import EMPTY_HINT as GLYPH_HINT
from .tglyph import FIT_KEYS, ZOOM_KEYS, TGlyph
from .tglyph_model import _read_shown, default_layer
from .tmetrics import EMPTY_HINT as TEXT_HINT
from .tmetrics import KEY_STEPS
from .tmetrics_model import NO_TEXT_NOTE, SHAPED_NOTE
from .ttext_model import DETAIL, SPACING, Line, TextLayout, TextStyle, TTextModel

__all__ = ["TText"]

ZOOM_RANGE = (0.25, 8.0)


class TText(TGlyph):
    """Owned preview over ``font``; see the module text."""

    has_bar = True  # a FlyWidget adds a ``TTextBar`` below it

    def __init__(
        self,
        font: Any,
        parent: Any = None,
        *,
        text: str | None = None,
        name: str | None = None,
        layer: str | None = None,
        mode: str | None = None,
        controls: bool = False,
        read_only: bool = True,
        label_prefix: str = "TText",
        hint_check: Any = None,
        host: Any = None,
        on_open_glyph: Callable[[str], Any] | None = None,
    ):
        """``mode`` is ``"glyph"`` or ``"text"``; by default text when ``text`` is given."""
        self.mode = mode or ("glyph" if text is None else "text")
        self.styles = {"glyph": DETAIL, "text": SPACING}
        self.lines_model = TTextModel(font)
        self.text_layout = TextLayout()
        self.on_open_glyph = on_open_glyph
        self.empty_hint, self.glyph_hint = TEXT_HINT, GLYPH_HINT
        self.shows_selection = True
        self.size: float | None = None
        self.text_zoom, self.scroll_y = 1.0, 0.0
        self._starting = self.mode == "text"
        self._paths: dict[Any, Any] = {}
        self._points: dict[Any, Any] = {}
        self._guides: dict[Any, Any] = {}
        self._layer_order: list[str] | None = None
        self._stale = False  # the font changed while the text was not on show
        self._generation = 0  # of the reads behind the three memos above
        self._dirty_view: list[Callable[[], Any]] = []
        super().__init__(
            font,
            name,
            None if self._starting else layer,
            parent,
            controls=controls,
            label_prefix=label_prefix,
            hint_check=hint_check,
            host=host,
            read_only=read_only,
        )
        self._text_controls()
        self._quiet_notes()
        self._starting = False
        if self.mode == "text":
            self.lines_model.current = layer
            self.set_text(text or "")

    def _quiet_notes(self) -> None:
        """One muted line under the canvas, only when there is something to say."""
        old = self.diagnostic
        self.diagnostic = _quiet_label(self.widget, (NO_TEXT_NOTE, SHAPED_NOTE))
        self.diagnostic.setWordWrap(True)
        self.layout.insertWidget(1, self.diagnostic)
        self.diagnostic.setText(str(_value(old, "text")))
        old.hide()

    def _text_controls(self) -> None:
        """The state a text bar edits. They stay hidden unless a bar shows them."""
        self.text_control = QtGui.QLineEdit(self.widget)
        self.text_control.setAccessibleName("Text")
        self.text_control.hide()
        self.kerning_control = QtGui.QCheckBox("Kerning", self.widget)
        self.kerning_control.setChecked(True)
        self.kerning_control.hide()
        for control, title, text in (
            (self.text_control, "Text", "The text of the preview."),
            (self.kerning_control, "Kerning", "Shows the text with kerning."),
        ):
            set_help(control, title, text)
        self.connect(self.text_control.textChanged, lambda *args: self._typed())
        self.connect(
            self.kerning_control.toggled,
            lambda *args: self.set_view(kerning=bool(self.kerning_control.isChecked())),
        )

    # --- state scripts read ----------------------------------------------------------
    @property
    def read_only(self) -> bool:
        return self.editor.read_only

    @property
    def cells(self) -> tuple[Any, ...]:
        """The shaped glyphs of the text, in drawing order."""
        return self.lines_model.cells

    @property
    def layer(self) -> str | None:
        return self.model.layer if self.mode == "glyph" else self.lines_model.current

    @property
    def style(self) -> TextStyle:
        """The style of the current mode."""
        return self.styles[self.mode]

    def set_style(
        self, style: TextStyle | None = None, *, mode: str | None = None, **changes: Any
    ) -> TextStyle:
        """Use ``style`` or change single fields, for the current ``mode`` or a given one."""
        mode = mode or self.mode
        self.styles[mode] = replace(style or self.styles[mode], **changes)
        if not self.closed:
            self.canvas.update()
            self._changed_view()
        return self.styles[mode]

    def on_view_changed(self, callback: Callable[[], Any]) -> None:
        """Call ``callback()`` after the mode, the text or the style changed (used by the bar)."""
        self._dirty_view.append(callback)

    def _changed_view(self) -> None:
        for callback in self._dirty_view:
            callback()

    # --- drawing data, remembered until the font changes -----------------------------
    def _forget(self) -> None:
        self._stale = False
        self.lines_model.forget()
        self._drop_drawings()

    def _drop_drawings(self) -> None:
        self._generation = self.lines_model.generation
        for memo in (self._paths, self._points, self._guides):
            memo.clear()
        self._layer_order = None

    def set_font(self, font: Any) -> None:
        """Show another font: the same text, or the same glyph when it has one."""
        if self.closed or font is self.font:
            return
        self.font = self.model.font = self.lines_model.font = font
        self.model.layer = None if font is None else default_layer(font)
        self.lines_model.current = None
        self.lines_model.lines = tuple(
            replace(line, layer=None, layers=()) for line in self.lines_model.lines
        )
        self._forget()
        if self.mode == "text":
            self.refresh()
            return
        self._stale = True
        name = self.model.name
        self.load(name if font is not None and name in font else None)

    def paths_of(self, item: Any) -> Any:
        """Painter paths of a placed glyph, or None when it has no readable outline."""
        if item.key not in self._paths:
            shape = self.lines_model.outline(item) if item.cell.present else None
            self._paths[item.key] = (
                None if shape is None else ttext_paint.make_paths(shape)
            )
        return self._paths[item.key]

    def points_of(self, item: Any) -> Any:
        """Contours, components and anchors of a placed glyph as plain values, or None."""
        if item.key not in self._points:
            layer = item.layer or self.lines_model._reads_for(None).defaultLayerName
            try:
                data = _read_shown(self.font, item.name, layer)[0]
            except Exception:  # noqa: BLE001 - the shape is still drawn without points
                data = None
            self._points[item.key] = data
        return self._points[item.key]

    def guides_of(self, layer: str | None, name: str) -> tuple:
        """``(x, y, angle)`` of the glyph guides on a layer; empty when unreadable."""
        key = (layer, name)
        if key not in self._guides:
            try:
                self._guides[key] = _read_guides(self.font, layer, name)
            except Exception:  # noqa: BLE001 - guides are an extra; the glyph is drawn
                self._guides[key] = ()
        return self._guides[key]

    def layer_index(self, layer: str | None) -> int:
        """Place of ``layer`` among the masters, for its colour."""
        if self._layer_order is None:
            self._layer_order = self.lines_model.known_layers()
        layer = layer or self.lines_model._reads_for(None).defaultLayerName
        order = self._layer_order
        return order.index(layer) if layer in order else len(order)

    def paint(self, canvas: Any) -> None:
        ttext_paint.paint(self, canvas)

    # --- glyph mode ------------------------------------------------------------------
    def load(self, name: str | None, layer: str | None = None) -> None:
        """Show one glyph (on ``layer`` when given) with details."""
        if self._starting:
            return  # a text preview does not read a glyph it will not show
        self._set_mode("glyph")
        super().load(name, layer)

    def _set_mode(self, mode: str) -> None:
        if self.mode != mode:
            self.mode = mode
            self._changed_view()

    # --- text mode -------------------------------------------------------------------
    def set_text(self, text: str) -> None:
        """Show ``text`` on the current master. A line break starts a new line."""
        self.set_lines([Line(part) for part in str(text).split("\n")])

    def set_masters(self, text: str, masters: Sequence[str]) -> None:
        """Show ``text`` once for each master, one below the other."""
        self.set_lines([Line(text, layer=master) for master in masters])

    def set_lines(self, lines: Iterable[Line | str]) -> None:
        """Show ``lines``; each may have its own master, or a master per glyph."""
        if self.closed:
            return
        self._set_mode("text")
        self.scroll_y = 0.0
        if self._stale:
            self._forget()
        try:
            self.lines_model.set_lines(lines)
            self._show_text_field()
        except Exception as error:  # noqa: BLE001
            self.text_layout = TextLayout()
            self.fail(error)
            return
        self._show_lines()

    def _show_text_field(self) -> None:
        lines = self.lines_model.lines
        texts = {line.text for line in lines}
        text = lines[0].text if len(texts) == 1 else self.lines_model.text
        blocked = self.text_control.blockSignals(True)
        try:
            if str(_value(self.text_control, "text")) != text:
                self.text_control.setText(text)
        finally:
            self.text_control.blockSignals(blocked)
        self._changed_view()

    def _typed(self) -> None:
        """The user typed in the bar: keep the masters of the lines."""
        text = str(_value(self.text_control, "text"))
        old = self.lines_model.lines
        if len({line.text for line in old}) == 1:
            self.set_lines([replace(line, text=text, layers=()) for line in old])
        else:
            self.set_text(text)

    def set_view(self, size: float | None = None, kerning: bool | None = None) -> float:
        """Set a fixed size in px/em (None keeps it) and kerning; return the size shown."""
        if size is not None:
            self.size = max(8.0, min(float(size), 512.0))
        if kerning is not None:
            blocked = self.kerning_control.blockSignals(True)
            self.kerning_control.setChecked(bool(kerning))
            self.kerning_control.blockSignals(blocked)
            self.set_shaping(kerning=bool(kerning))
        elif not self.closed:
            self._show_lines()
        return self.text_layout.scale * self.lines_model.metrics.upm

    def set_shaping(self, **changes: Any) -> None:
        """Change ``features``, ``direction``, ``script``, ``language`` or ``kerning``."""
        if self.closed:
            return
        model = self.lines_model
        model.settings = replace(model.settings, **changes)
        model.fixed_direction = model.fixed_direction or "direction" in changes
        try:
            model.reshape()
        except Exception as error:  # noqa: BLE001
            self.fail(error)
        self._show_lines()

    def set_layer(self, layer: str | None) -> None:
        """Show the glyph, or the lines without a master of their own, on ``layer``."""
        if self.closed:
            return
        self.lines_model.current = layer
        if self.mode == "glyph":
            self._stale = True
            super().load(self.model.name, layer)
            return
        self.refresh()

    def _show_lines(self) -> None:
        """Lay the lines out again and repaint."""
        if self.closed or self.mode != "text":
            return
        if self._generation != self.lines_model.generation:
            self._drop_drawings()  # the model saw another master and read again
        try:
            self._layout_lines()
            self.diagnostic.setText(self.lines_model.status)
        except Exception as error:  # noqa: BLE001
            self.fail(error)
        self.readout.setText("")
        self.canvas.update()

    def _layout_lines(self) -> None:
        width, height = self._size()
        for _ in range(2):  # the second pass is needed only when the scroll was too far
            self.text_layout = self.lines_model.layout(
                width, height, size=self.size, zoom=self.text_zoom, scroll=self.scroll_y
            )
            limit = max(self.text_layout.height - height, 0.0)
            if self.scroll_y <= limit:
                return
            self.scroll_y = limit

    def reflow(self) -> None:
        """Fit the content again after the pane changed its size."""
        self.fit() if self.mode == "glyph" else self._show_lines()

    def highlight_cell(self, index: int) -> bool:
        """Mark the glyph at ``index`` of the text; False when there is none."""
        if self.closed or not 0 <= index < len(self.lines_model.placed):
            return False
        self.lines_model.select(index)
        self._reveal()
        self.canvas.update()
        return True

    def highlight_pair(self, left: str, right: str) -> bool:
        """Mark the first ``right`` that follows ``left``; False when there is none."""
        index = self.lines_model.find_pair(left, right)
        return index is not None and self.highlight_cell(index)

    def _reveal(self) -> None:
        index = self.lines_model.selected
        if index is None or index >= len(self.text_layout.origins):
            return
        scale, model = self.text_layout.scale, self.lines_model
        _x, baseline = self.text_layout.origins[index]
        over = baseline - model.top * scale
        under = baseline - model.bottom * scale - self._size()[1]
        if over < 0 or under > 0:
            self.scroll_y = max(self.scroll_y + (over if over < 0 else under), 0.0)
            self._layout_lines()

    # --- both modes: refresh, follow, input ------------------------------------------
    def fail(self, error: Exception) -> None:
        if hasattr(self, "diagnostic"):
            super().fail(error)

    def refresh(self) -> None:
        """Read the font again and keep the view."""
        if self.closed:
            return
        self._forget()
        if self.mode == "glyph":
            self._stale = True
            super().refresh()
            return
        self.lines_model.font = self.font
        try:
            self.lines_model.reshape()
        except Exception as error:  # noqa: BLE001
            self.text_layout = TextLayout()  # nothing is placed
            self.fail(error)
            return
        self._show_lines()

    def follow(self) -> None:
        """FontLab reported a change. The text is read again when it is on show."""
        if self.closed:
            return
        if self.mode == "glyph":
            self._stale = True
            self._guides.clear()
            super().follow()
            if self.style.guides:
                self.canvas.update()
            return
        self.refresh()

    def fit(self) -> None:
        if self.mode == "glyph":
            super().fit()
            return
        self.text_zoom, self.scroll_y = 1.0, 0.0
        self._show_lines()

    def resized(self) -> None:
        """The canvas has a new size."""
        if self.closed:
            return
        if self.mode == "text":
            self._show_lines()
        elif not self.model.view.adjusted:
            self.fit()

    def zoom(
        self, factor: float, x: float | None = None, y: float | None = None
    ) -> None:
        if self.mode == "glyph":
            super().zoom(factor, x, y)
            return
        low, high = ZOOM_RANGE
        self.text_zoom = min(max(self.text_zoom * factor, low), high)
        self._show_lines()

    def wheel(self, delta: float, x: float, y: float) -> None:
        """Text longer than the pane scrolls; otherwise the wheel zooms."""
        if self.mode == "text" and self.text_layout.height > self._size()[1] + 1:
            self.scroll_y = max(self.scroll_y - delta / 2.0, 0.0)
            self._show_lines()
            return
        super().wheel(delta, x, y)

    def press(self, x: float, y: float, button: Any, modifiers: Any = 0) -> None:
        if self.mode == "glyph":
            super().press(x, y, button, modifiers)
            return
        if self.closed or button != QtCore.Qt.LeftButton:
            return
        index = self.lines_model.item_at(self.text_layout, x, y)
        if index is not None:
            self.highlight_cell(index)

    def move(self, x: float, y: float) -> None:
        if self.mode == "glyph":
            super().move(x, y)

    def release(self, x: float | None = None, y: float | None = None) -> None:
        if self.mode == "glyph":
            super().release(x, y)

    def double_click(self, x: float, y: float, button: Any, modifiers: Any = 0) -> None:
        """Open the glyph under the pointer: the script's callback, or the glyph mode here."""
        if self.mode == "glyph":
            super().double_click(x, y, button, modifiers)
            return
        index = self.lines_model.item_at(self.text_layout, x, y)
        if index is None or self.closed:
            return
        item = self.lines_model.placed[index]
        if not item.cell.present:
            return
        if self.on_open_glyph is not None:
            try:
                self.on_open_glyph(item.name)
            except Exception as error:  # noqa: BLE001
                self.fail(error)
            return
        default = self.lines_model._reads_for(None).defaultLayerName
        self.load(item.name, item.layer or default)

    def key_press(
        self, key: Any, modifiers: Any = 0, auto_repeat: bool = False
    ) -> bool:
        if self.closed:
            return False
        qt = QtCore.Qt
        if self.mode == "glyph":
            back = key == getattr(qt, "Key_Escape", None) and self.editor.pen is None
            if back and self.lines_model.placed:
                self._set_mode("text")
                self.refresh() if self._stale else self._show_lines()
                return True
            return super().key_press(key, modifiers, auto_repeat)
        for name, step in KEY_STEPS.items():
            if key == getattr(qt, name, None):
                moved = self.lines_model.move(step)
                self._reveal()
                self.canvas.update()
                return moved
        for name, factor in ZOOM_KEYS.items():
            if key == getattr(qt, name, None):
                self.zoom(factor)
                return True
        if any(key == getattr(qt, name, None) for name in FIT_KEYS):
            self.fit()
            return True
        return False

    def close(self) -> None:
        self.on_open_glyph = None
        self._dirty_view.clear()
        super().close()


def _read_guides(font: Any, layer: str | None, name: str) -> tuple:
    """Guides from the live FontLab layer, else from a FontParts glyph."""
    package = package_of(font)
    if package is not None:
        glyph = package.findName(name)
        found = glyph.findLayer(layer or package.defaultMaster)
        return tuple(
            (float(g.centerPoint.x()), float(g.centerPoint.y()), float(g.angle))
            for g in found.guidelines
            if not g.isHint
        )
    source = font.getLayer(layer or font.defaultLayerName)[name]
    return tuple((float(g.x), float(g.y), float(g.angle)) for g in source.guidelines)
