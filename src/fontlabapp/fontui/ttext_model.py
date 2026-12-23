# this_file: src/fontlabapp/fontui/ttext_model.py
# SPDX-License-Identifier: Apache-2.0
"""Qt-free model of TText: lines of glyph layers, their style and their layout.

What: ``Line`` is one line of text with its own master and, when wanted, a
layer per glyph. ``TextStyle`` says which details are drawn. ``TTextModel``
shapes each line (one ``TMetricsModel`` per run of glyphs on the same layer)
and ``layout`` places everything in a pane, as large as fits.
Notation: ``A/B.sc/C`` mixes characters and glyph names; ``/name@Layer``
takes one glyph from another layer. A layer name may contain spaces: the
longest layer name of the font that matches wins.
Kerning applies inside a run only. Two masters have no common kerning, so
there is none where the layer changes.
Use: ``fontlabapp.fontui.ttext.TText`` draws it; tests drive it directly.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from itertools import groupby
from typing import Any
from unicodedata import bidirectional

from ._font_reads import FontReads
from .shaping import _is_names_run
from .tglyph_model import layer_names
from .tmetrics_model import Cell, Metrics, Settings, TMetricsModel, read_metrics

__all__ = [
    "DETAIL",
    "FILLED",
    "FILLS",
    "OUTLINES",
    "SPACING",
    "Line",
    "Placed",
    "TTextModel",
    "TextLayout",
    "TextStyle",
    "parse_line",
]

FILLS = ("solid", "tint", "none")
OUTLINES = ("none", "same", "master", "contour")
MARGIN = 12.0  # px around the text
ROW_GAP = 0.12  # gap between rows, share of the row height
MIN_SIZE = 24.0  # px/em; smaller text scrolls instead
EXTRA_ROOM = 0.35  # most room that tall accents add above or below a row, share of the em
MEASURED = 60  # different glyphs measured for the height of a row
MAX_ROWS = 40  # rows tried when the text is fitted into the pane
_SPACES = frozenset(("space", "uni0020", "uni00A0", "nbspace", "uni2003", "emspace"))
_DEFAULT_ONLY = " Current master:"  # the rest of a note that differs per master
KEEP_ROW = 0.6  # a line stays unbroken while it is at least this large, relative to the broken text


@dataclass(frozen=True)
class TextStyle:
    """What is drawn of each glyph. Colours come from the theme, not from here."""

    fill: str = "solid"
    opacity: float = 0.3  # of the ``tint`` fill
    outline: str = "none"
    nodes: bool = False
    handles: bool = False
    anchors: bool = False
    guides: bool = False
    metrics: bool = True
    sidebearings: bool = True
    kerning: bool = False
    labels: bool = False

    def __post_init__(self) -> None:
        if self.fill not in FILLS:
            raise ValueError(f"fill must be one of {FILLS}, not {self.fill!r}")
        if self.outline not in OUTLINES:
            raise ValueError(f"outline must be one of {OUTLINES}, not {self.outline!r}")
        if not 0 <= self.opacity <= 1:
            raise ValueError("opacity must be between 0 and 1")

    @property
    def needs_points(self) -> bool:
        """True when drawing needs the points of each glyph, not only its shape."""
        return self.nodes or self.handles or self.anchors or self.outline == "contour"


FILLED = TextStyle(metrics=False, sidebearings=False)
SPACING = TextStyle()
DETAIL = TextStyle(
    fill="tint", outline="same", nodes=True, handles=True, anchors=True, labels=True
)


@dataclass(frozen=True)
class Line:
    """One line: ``text``, its ``layer`` (None: the current master) and an optional ``label``.

    ``layers`` gives a layer for each glyph name or character of ``text``, in
    order; None or a short list falls back to ``layer``.
    """

    text: str
    layer: str | None = None
    layers: tuple[str | None, ...] = ()
    label: str = ""


@dataclass(frozen=True)
class Placed:
    """One glyph of a line: its layer, its cell and its position in font units."""

    line: int
    layer: str | None
    cell: Cell
    x: float  # from the start of the unbroken line
    span: float  # advance with kerning
    run: int  # glyphs of one run share a master and kerning

    @property
    def name(self) -> str:
        return self.cell.name

    @property
    def key(self) -> tuple[str | None, str]:
        """Two masters of one glyph are two drawings."""
        return self.layer, self.cell.name


@dataclass(frozen=True)
class TextLayout:
    """Pixel positions: ``origins`` is ``(x, baseline)`` per glyph, ``baselines`` one per row."""

    scale: float = 1.0
    origins: tuple[tuple[float, float], ...] = ()
    baselines: tuple[float, ...] = ()
    row_lines: tuple[int, ...] = ()  # the line each row belongs to
    width: float = 0.0
    height: float = 0.0


def _layer_after(text: str, known: Sequence[str]) -> str:
    """The layer name at the start of ``text``: the longest known one, else up to a space."""
    found = max((n for n in known if n and text.startswith(n)), key=len, default="")
    if found:
        return found
    end = next((i for i, c in enumerate(text) if c.isspace() or c == "/"), len(text))
    return text[:end]


def _tokens(text: str, known: Sequence[str]) -> Iterator[tuple[str, str | None, bool]]:
    """``(token, layer, is_name)`` for each glyph name or character of ``text``."""
    i = 0
    while i < len(text):
        if text[i] != "/" or i + 1 == len(text) or text[i + 1].isspace():
            yield text[i], None, False
            i += 1
            continue
        if text[i + 1] == "/":  # "//" is a slash
            yield "/", None, False
            i += 2
            continue
        end = i + 1
        while end < len(text) and text[end] not in "/@" and not text[end].isspace():
            end += 1
        name, layer = text[i + 1 : end], None
        if end < len(text) and text[end] == "@":
            layer = _layer_after(text[end + 1 :], known)
            end += 1 + len(layer)
        if end < len(text) and text[end] == " ":
            end += 1  # one space ends a name, as in FontLab
        yield name, layer or None, True
        i = end


def _starts_rtl(line: Line) -> bool:
    """True when the first letter with a direction is Hebrew, Arabic or alike.

    Glyph names have no direction here.
    """
    for token, _layer, is_name in _tokens(line.text, ()):
        kind = "" if is_name else bidirectional(token)
        if kind in ("L", "R", "AL"):
            return kind != "L"
    return False


def _by_direction(chars: Sequence[str]) -> Iterator[tuple[bool, list[str]]]:
    """``(rtl, characters)`` parts of a right-to-left line: Latin words and numbers stay as they are.

    Marks and spaces go with the letters around them, or with the line. This is
    not the full Unicode bidirectional algorithm.
    """
    kinds = [bidirectional(char) for char in chars]
    fixed = [
        True if kind in ("R", "AL") else False if kind in ("L", "EN", "AN") else None
        for kind in kinds
    ]
    after, following = True, []
    for rtl in reversed(fixed):
        after = after if rtl is None else rtl
        following.append(after)
    before, parts = True, []
    for char, rtl, after in zip(chars, fixed, reversed(following), strict=True):
        before = before if rtl is None else rtl
        parts.append((before or after if rtl is None else rtl, char))
    for rtl, part in groupby(parts, key=lambda item: item[0]):
        yield rtl, [char for _rtl, char in part]


def parse_line(
    line: Line, known: Sequence[str]
) -> list[tuple[str | None, bool, list[str]]]:
    """Split ``line`` into runs ``(layer, is_names, tokens)`` that can be shaped together."""
    runs: list[tuple[str | None, bool, list[str]]] = []
    for index, (token, own, is_name) in enumerate(_tokens(line.text, known)):
        given = line.layers[index] if index < len(line.layers) else None
        layer = own or given or line.layer
        if runs and runs[-1][0] == layer and runs[-1][1] == is_name:
            runs[-1][2].append(token)
        else:
            runs.append((layer, is_name, [token]))
    return runs


def _wrap(spans: Sequence[float], width: float, spaces: Sequence[bool] = ()) -> list[int]:
    """Row of each span when rows are at most ``width`` wide, broken after a space if there is one.

    A space at the end of a row may stand outside the width, as in any text.
    """
    rows, row, used, start, stop = [0] * len(spans), 0, 0.0, 0, None
    for index, span in enumerate(spans):
        is_space = bool(spaces) and spaces[index]
        if index > start and used + span > width + 1e-6 and not is_space:
            begin = stop if stop is not None else index
            row, start, stop = row + 1, begin, None
            for moved in range(begin, index):
                rows[moved] = row
            used = sum(spans[begin:index])
        rows[index] = row
        used += span
        if is_space:
            stop = index + 1
    return rows


@dataclass
class TTextModel:
    """The lines TText shows, shaped, with a selected glyph."""

    font: Any
    lines: tuple[Line, ...] = ()
    settings: Settings = field(default_factory=Settings)
    placed: tuple[Placed, ...] = ()
    metrics: Metrics = field(default_factory=Metrics)
    top: float = 800.0  # of a row, above the baseline; see _extent
    bottom: float = -200.0
    status: str = ""
    selected: int | None = None
    current: str | None = None  # the layer of lines without one
    fixed_direction: bool = False  # else the first strong character of a line decides
    generation: int = 0  # grows when the remembered reads are dropped
    _reads: dict[str | None, FontReads] = field(default_factory=dict, repr=False)
    _outlines: dict[Any, Any] = field(default_factory=dict, repr=False)
    _runs: list[TMetricsModel] = field(default_factory=list, repr=False)
    _rtl: tuple[bool, ...] = ()  # of each line, set by ``reshape``

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)

    @property
    def _given_direction(self) -> bool:
        """True when a script set the direction of all lines."""
        return self.fixed_direction or self.settings.direction == "rtl"

    @property
    def cells(self) -> tuple[Cell, ...]:
        """The cells of all lines, in drawing order."""
        return tuple(item.cell for item in self.placed)

    def known_layers(self) -> list[str]:
        return layer_names(self.font) if self.font is not None else []

    def set_lines(self, lines: Iterable[Line | str]) -> None:
        self.lines = tuple(Line(i) if isinstance(i, str) else i for i in lines)
        self.reshape()

    def forget(self) -> None:
        """Drop every remembered read: the font may have changed."""
        reads = self._reads.get(None)
        self._drop_reads()
        if reads is not None:
            reads.reset()

    def set_font(self, font: Any) -> None:
        """Read another font from now on. The old one may be closed, so nothing asks it."""
        self.font, self.current = font, None
        self.lines = tuple(replace(i, layer=None, layers=()) for i in self.lines)
        self._drop_reads()

    def _drop_reads(self) -> None:
        self._reads.clear()
        self._outlines.clear()
        self.generation += 1

    def _reads_for(self, layer: str | None) -> FontReads:
        if layer not in self._reads:
            self._reads[layer] = (
                FontReads(self.font)
                if layer is None
                else self._reads_for(None).for_master(layer)
            )
        return self._reads[layer]

    def _resolve(self, layer: str | None) -> str | None:
        """None for the default master, which Fontport reads without a layer lookup."""
        wanted = layer or self.current
        if wanted is None:
            wanted = getattr(self._reads_for(None), "current_master", None)
        default = getattr(self._reads_for(None), "defaultLayerName", None)
        return None if wanted == default else wanted

    def _run(
        self, layer: str | None, is_names: bool, tokens: list[str], rtl: bool
    ) -> Any:
        text = "".join(f"/{t} " for t in tokens) if is_names else "".join(tokens)
        model = TMetricsModel(self._reads_for(layer), layer=layer)
        direction = "rtl" if rtl else "ltr"
        model.settings = replace(self.settings, text=text, direction=direction)
        with model.outline_scope(self._outlines):
            model.reshape()
        return model

    def _joined(self, runs: list[Any]) -> list[Any]:
        """Join neighbours on one layer: characters beside ``/names`` become names and kern."""
        joined: list[Any] = []
        for layer, is_names, tokens in runs:
            text = "".join(tokens)  # shaping would read "/A" as a glyph name
            if not is_names and (not text.strip() or _is_names_run(text)):
                tokens, is_names = self._char_names(tokens), True
            if joined and joined[-1][0] == layer:
                _, before_names, before = joined[-1]
                if before_names != is_names:
                    before = before if before_names else self._char_names(before)
                    tokens = tokens if is_names else self._char_names(tokens)
                joined[-1] = (layer, before_names or is_names, before + tokens)
            else:
                joined.append((layer, is_names, tokens))
        return joined

    def _directed(self, is_names: bool, tokens: list[str], rtl: bool) -> Iterator[Any]:
        """``(is_names, tokens, rtl)`` parts of a run that go in one direction."""
        if is_names or not rtl or self._given_direction:
            yield is_names, tokens, rtl
            return
        for part_rtl, part in _by_direction(tokens):
            named = _is_names_run("".join(part))  # shaping would read "/A" as a name
            yield named, self._char_names(part) if named else part, part_rtl

    def _char_names(self, chars: Iterable[str]) -> list[str]:
        """Glyph names of ``chars``; an unencoded one shows as its missing ``uniXXXX``."""
        reads = self._reads_for(None)
        rows = reads.unicode_names()
        return [
            rows.get(ord(c)) or ("space" if c.isspace() else f"uni{ord(c):04X}")
            for c in chars
        ]

    def reshape(self) -> None:
        """Shape all lines again with the remembered font reads.

        The reads belong to the masters that were current and default at that
        time; when FontLab has others now, the font is read again.
        """
        shared = self._reads.get(None)
        if shared is not None and shared.master_changed():
            self.forget()
        self.placed, self._runs, notes = (), [], []
        given = self.settings.direction == "rtl"
        self._rtl = tuple(
            given if self._given_direction else _starts_rtl(line) for line in self.lines
        )
        self.metrics = read_metrics(self.font)
        self.top, self.bottom = self.metrics.top, self.metrics.bottom
        if self.font is None:
            self.status = "No font"
            return
        known = self.known_layers()
        placed: list[Placed] = []
        for number, line in enumerate(self.lines):
            runs, rtl = [], self._rtl[number]
            for layer, is_names, tokens in self._joined(parse_line(line, known)):
                if layer is not None and layer not in known:
                    notes.append(f"Layer {layer} is not in this font")
                shown = self._resolve(layer)
                for part in self._directed(is_names, tokens, rtl):
                    runs.append(self._run(shown, *part))
            x = 0.0
            for model in reversed(runs) if rtl else runs:
                for note in model.status.split("; "):
                    note = note.partition(_DEFAULT_ONLY)[0]
                    if note not in notes:
                        notes.append(note)
                if not model.cells:
                    continue
                self._runs.append(model)
                for cell in model.cells:
                    index = cell.index + 1
                    span = (
                        model.cells[index].x - cell.x
                        if index < len(model.cells)
                        else max(cell.width + cell.kern, 0.0)
                    )
                    placed.append(
                        Placed(
                            number,
                            model.layer,
                            cell,
                            x + cell.x,
                            span,
                            len(self._runs) - 1,
                        )
                    )
                x += model.cells[-1].x + span
        self.placed = tuple(placed)
        self.top, self.bottom = self._extent()
        self.status = "; ".join(notes)
        if self.selected is not None and self.selected >= len(placed):
            self.selected = len(placed) - 1 if placed else None

    def _extent(self) -> tuple[float, float]:
        """Top and bottom of a row: the font's own, or more for tall accents.

        A stray contour far away must not make the text tiny, so the extra room is
        limited, and a long text is measured by its first different glyphs.
        """
        top, bottom = self.metrics.top, self.metrics.bottom
        most = self.metrics.upm * EXTRA_ROOM
        first: dict[tuple[Any, str], Placed] = {}
        for item in self.placed:
            first.setdefault((item.layer, item.name), item)
            if len(first) == MEASURED:
                break
        high, low = top, bottom
        for item in first.values():
            bounds = getattr(self.outline(item), "bounds", None)
            if bounds is not None:
                low, high = min(low, bounds[1]), max(high, bounds[3])
        return min(high, top + most), max(low, bottom - most)

    def outline(self, item: Placed) -> Any | None:
        """The decomposed outline of ``item`` on its own layer; None when it cannot be read."""
        model = self._runs[item.run]
        try:
            with model.outline_scope(self._outlines):
                return model.outline_of(model.source, item.name)
        except Exception:  # noqa: BLE001 - a broken glyph is drawn as its name
            return None

    # --- layout ----------------------------------------------------------------------
    def _line_items(self) -> list[list[Placed]]:
        items: list[list[Placed]] = [[] for _ in self.lines]
        for item in self.placed:
            items[item.line].append(item)
        return items

    def _rows(self, lines: list[list[Placed]], width: float) -> list[tuple[int, list]]:
        """``(line, glyphs)`` per row for rows of at most ``width`` font units."""
        rows: list[tuple[int, list[Placed]]] = []
        for number, items in enumerate(lines):
            rtl = self._rtl[number]
            order = items[::-1] if rtl else items
            split: dict[int, list[Placed]] = {0: []}
            spaces = [i.name in _SPACES for i in order]
            broken = _wrap([i.span for i in order], width, spaces)
            for item, row in zip(order, broken, strict=True):
                split.setdefault(row, []).append(item)
            for row in split.values():
                rows.append((number, row[::-1] if rtl else row))
        return rows

    def _fit(self, lines: list[list[Placed]], width: float, height: float) -> float:
        """The largest scale at which all rows fit in ``width`` x ``height`` px."""
        em = self.top - self.bottom
        count = max(len(lines), 1)

        def tall(rows: int) -> float:
            return height / (em * (rows + ROW_GAP * (rows - 1)))

        longest = max((sum(i.span for i in items) for items in lines), default=0.0)
        whole = min(tall(count), width / longest if longest > 0 else tall(count))
        for rows in range(count, count + MAX_ROWS):
            broken = tall(rows)
            if len(self._rows(lines, width / broken)) <= rows:
                break
        else:
            broken = 0.0
        scale = whole if whole >= broken * KEEP_ROW else broken
        return max(scale, MIN_SIZE / self.metrics.upm)

    def layout(
        self,
        width: float,
        height: float,
        *,
        size: float | None = None,
        zoom: float = 1.0,
        scroll: float = 0.0,
    ) -> TextLayout:
        """Place the glyphs in a pane; ``size`` (px/em) switches the automatic size off."""
        room = max(width - 2 * MARGIN, 1.0)
        tall = max(height - 2 * MARGIN, 1.0)
        lines = self._line_items()
        metrics = self.metrics
        scale = size / metrics.upm if size else self._fit(lines, room, tall)
        scale *= zoom
        fits = size is None and zoom <= 1.0
        rows = self._rows(lines, room / scale if self._breaks(lines, room / scale, fits) else 1e12)
        em = (self.top - self.bottom) * scale
        step = em * (1 + ROW_GAP)
        content = max(len(rows), 1) * step - em * ROW_GAP
        top = MARGIN + max((tall - content) / 2, 0.0) - scroll
        where: dict[int, tuple[float, float]] = {}
        baselines = []
        for number, (line, items) in enumerate(rows):
            baseline = top + number * step + self.top * scale
            baselines.append(baseline)
            start = min((i.x for i in items), default=0.0)
            row_width = sum(i.span for i in items) * scale
            left = width - MARGIN - row_width if self._rtl[line] else MARGIN
            for item in items:
                where[id(item)] = (left + (item.x - start) * scale, baseline)
        return TextLayout(
            scale,
            tuple(where[id(item)] for item in self.placed),
            tuple(baselines),
            tuple(line for line, _ in rows),
            width,
            max(content + 2 * MARGIN, height),
        )

    def _breaks(self, lines: list[list[Placed]], width: float, fits: bool) -> bool:
        """False when every line already fits: rounding must not break the last glyph."""
        longest = max((sum(i.span for i in items) for items in lines), default=0.0)
        return not (fits and longest <= width * 1.0001)

    # --- selection -------------------------------------------------------------------
    def item_at(self, layout: TextLayout, x: float, y: float) -> int | None:
        """Index of the glyph under pixel ``(x, y)``, or None."""
        top, bottom = self.top, self.bottom
        pairs = zip(self.placed, layout.origins, strict=True)
        for index, (item, (left, baseline)) in enumerate(pairs):
            right = left + max(item.span, 1.0) * layout.scale
            if (
                left <= x < right
                and baseline - top * layout.scale <= y < baseline - bottom * layout.scale
            ):
                return index
        return None

    def select(self, index: int | None) -> bool:
        if index is not None and not 0 <= index < len(self.placed):
            return False
        changed, self.selected = index != self.selected, index
        return changed

    def move(self, step: str) -> bool:
        """Move the selection: ``left``, ``right``, ``home`` or ``end``."""
        last = len(self.placed) - 1
        if last < 0:
            return False
        if step in ("home", "end"):
            return self.select(self._line_end(step == "home")) or True
        offset = {"left": -1, "right": 1}.get(step)
        if offset is None:
            return False
        if self.selected is None:
            return self.select(0 if offset > 0 else last)
        return self.select(max(0, min(last, self.selected + offset))) or True

    def _line_end(self, first: bool) -> int:
        """The glyph that is read first or last. ``placed`` runs from left to right."""
        last = len(self.placed) - 1
        line = self.placed[0 if first else last].line
        if not self._rtl[line]:
            return 0 if first else last
        found = [i for i, item in enumerate(self.placed) if item.line == line]
        return found[-1] if first else found[0]

    def selected_item(self) -> Placed | None:
        return self.placed[self.selected] if self.selected is not None else None

    def find_pair(self, left: str, right: str) -> int | None:
        """Index of the first ``right`` that follows ``left`` in reading order on one line."""
        for index in range(len(self.placed) - 1):
            first, second = self.placed[index], self.placed[index + 1]
            if first.line != second.line:
                continue
            rtl = self._rtl[first.line]
            if rtl:
                first, second = second, first
            if first.name == left and second.name == right:
                return index if rtl else index + 1
        return None
