# this_file: src/fontlabapp/fontui/fly_page.py
# SPDX-License-Identifier: Apache-2.0
"""FlyPage: the controls of one tab, in up to three areas, and its shared inputs.

What: ``inputs`` (left: what the tool works on), ``process`` (middle: how it
changes and the result) and ``extras`` (right: output and rare settings). Each
is a vertical layout. An area appears when a script first uses it.
``add_glyphs`` and ``add_masters`` build the two inputs most tools need.
Used by ``fly.FlyWidget.add_page`` and by the panels of the studios.
"""

from collections.abc import Callable, Sequence
from typing import Any

from PythonQt import QtCore, QtGui

from ..qt.compact import MARGIN, SPACING
from ..qt.help import set_help
from ..qt.properties import value
from ._text_field import text_field
from .lifecycle import Owned

SIDE_WIDTH = 210  # least first width of the left and right areas, px
_SIDE_SHARE = 0.22  # of a big window, as in FontLab's Actions dialog
MASTER_HELP = {
    "ticks": "Tick the masters to change. Click a name to see that master in the preview.",
    "one": "Click the master to work on. The preview shows it.",
    "one or all": "Click the master to work on. The preview shows it.",
}
MASTER_ROWS = 12  # a longer list of masters scrolls
_ORDER = ("inputs", "process", "extras")


class FlyPage(Owned):
    """Three areas in a horizontal splitter; see the module text."""

    def __init__(self, parent: Any = None, say: Callable[[str], Any] | None = None):
        super().__init__(parent)
        self.say = say or (lambda text: None)
        self._say_error = say
        self.children: list[Any] = []
        self.areas: dict[str, Any] = {}
        self.on_areas_changed: Callable[[], Any] | None = None
        self.on_shown: Callable[[], Any] | None = None  # the user opened this tab
        self.uses_preview = True  # False: this tab is about something without glyphs
        self.splitter = QtGui.QSplitter(QtCore.Qt.Horizontal, self.widget)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(1)  # a line; Qt still gives it a wide grip
        self.layout.addWidget(self.splitter, 1)
        self.process  # noqa: B018 - the required area exists from the start

    def _area(self, name: str) -> Any:
        if name not in self.areas:
            box = QtGui.QWidget(self.splitter)
            layout = QtGui.QVBoxLayout(box)
            layout.setSpacing(SPACING)
            self.areas[name] = box
            present = [key for key in _ORDER if key in self.areas]
            self.splitter.insertWidget(present.index(name), box)
            self._arrange(present)
            if self.on_areas_changed is not None:
                self.on_areas_changed()
        return self.areas[name].layout()

    def _arrange(self, present: list[str]) -> None:
        """Side areas keep their width; the middle takes the rest."""
        for index, key in enumerate(present):
            left = 0 if index == 0 else MARGIN
            right = 0 if index == len(present) - 1 else MARGIN
            self.areas[key].layout().setContentsMargins(left, 0, right, 0)
            self.splitter.setStretchFactor(index, 1 if key == "process" else 0)
        middle = max(value(self.areas["process"], "sizeHint").width(), 2 * SIDE_WIDTH)
        self.splitter.setSizes(
            [middle if key == "process" else SIDE_WIDTH for key in present]
        )

    def share_width(self, width: int) -> None:
        """First widths in a big window: the side areas get a share of ``width``."""
        side = max(SIDE_WIDTH, int(width * _SIDE_SHARE))
        present = [key for key in _ORDER if key in self.areas]
        middle = max(width - side * (len(present) - 1), side)
        self.splitter.setSizes([middle if k == "process" else side for k in present])

    @property
    def inputs(self) -> Any:
        return self._area("inputs")

    @property
    def process(self) -> Any:
        return self._area("process")

    @property
    def extras(self) -> Any:
        return self._area("extras")

    def show_extras(self, shown: bool) -> None:
        """The user opens or closes the right area; its settings stay as they are."""
        if "extras" in self.areas:
            self.areas["extras"].setVisible(bool(shown))

    def embed(self, child: Any) -> Any:
        """Own ``child`` and return its widget."""
        if isinstance(child, Owned):
            self.children.append(child)
            child._say_error = child._say_error or self._say_error
            return child.widget
        return child

    def add_row(
        self, area: Any, text: str, control: Any, help: str = "", stretch: bool = False
    ) -> Any:
        """A caption and ``control`` on one line of ``area`` (one of the three layouts)."""
        line = QtGui.QHBoxLayout()
        caption = QtGui.QLabel(text, self.widget)
        caption.setBuddy(control)
        control.setAccessibleName(text)
        line.addWidget(caption)
        line.addWidget(control, 1 if stretch else 0)
        if not stretch:
            line.addStretch(1)
        area.addLayout(line)
        if help:
            set_help(control, text, help)
        return control

    def process_row(self, text: str, control: Any, help: str = "") -> Any:
        return self.add_row(self.process, text, control, help)

    def add_table(
        self, columns: Sequence[str], on_row: Callable[..., Any] | None = None
    ) -> Any:
        """The result table: it takes the free space of the middle area."""
        from .table import GlyphTable

        table = GlyphTable(columns, self.widget)
        if on_row is not None:
            table.row_selected.connect(on_row)
        self.process.addWidget(self.embed(table), 1)
        return table

    def add_glyphs(self, **options: Any) -> "GlyphInput":
        control = GlyphInput(self.widget, say=self.say, **options)
        self.inputs.addWidget(self.embed(control), 2)
        return control

    def add_masters(self, **options: Any) -> "MasterInput":
        control = MasterInput(self.widget, **options)
        self.inputs.addWidget(self.embed(control))
        return control

    def close(self) -> None:
        while self.children:
            self.children[-1].close()
            self.children.pop()
        self.on_areas_changed = self.on_shown = None
        super().close()


class GlyphInput(Owned):
    """The glyphs a tool works on: typed names, or the selection in the Font window.

    ``field`` holds the names; ``targets`` (``GlyphTargets``) checks them, and
    ``names()`` returns them. The list shows one name on each line; a click calls
    ``on_current(name)``, which most tools use to show the glyph in the preview.
    ``on_change()`` runs after the names changed.
    """

    def __init__(
        self,
        parent: Any = None,
        *,
        say: Callable[[str], Any] = lambda text: None,
        read_selection: Callable[[], Sequence[str]] | None = None,
        on_change: Callable[[], Any] | None = None,
        on_current: Callable[[str], Any] | None = None,
        title: str = "Glyphs",
    ):
        super().__init__(parent)
        from ..studios._kerning_ui import GlyphTargets

        self.title, self.say = title, say
        self.read_selection = read_selection or selected_names
        self.on_change, self.on_current = on_change, on_current
        self.caption = QtGui.QLabel(title, self.widget)
        self.field = text_field(self.widget)
        self.field.setPlaceholderText("Glyph names")
        self.field.setAccessibleName(title)
        self.button = QtGui.QPushButton("Use font selection", self.widget)
        self.button.setAccessibleName("Use font selection")
        self.view = QtGui.QListWidget(self.widget)
        self.view.setUniformItemSizes(True)
        self.view.setAccessibleName(f"{title} list")
        set_help(self.field, title, "Glyph names with spaces between them.")
        set_help(
            self.button,
            "Use font selection",
            "Reads the glyphs that are selected in the Font window.",
        )
        set_help(
            self.view, f"{title} list", "Click a glyph to see it in the preview."
        )
        self.targets = GlyphTargets(self.field, say)
        for control in (self.caption, self.field, self.button):
            self.layout.addWidget(control)
        self.layout.addWidget(self.view, 1)
        self.connect(self.field.textChanged, lambda *args: self._changed())
        self.connect(self.button.clicked, lambda *args: self.use_selection())
        self.connect(self.view.currentTextChanged, self._current)

    def names(self) -> list[str]:
        """The glyph names; ValueError when the list no longer matches the selection."""
        return self.targets.names()

    def set_names(self, names: Sequence[str]) -> bool:
        return self.targets.load(names)

    def use_selection(self) -> None:
        try:
            names = list(self.read_selection())
        except Exception as error:  # noqa: BLE001 - a button reports; it never raises
            self.say(f"Error: {error}")
            return
        if not names:
            self.say("Select glyphs in the Font window first.")
            return
        self.set_names(names)

    def _changed(self) -> None:
        names = self.targets._parsed()
        blocked = self.view.blockSignals(True)
        try:
            self.view.clear()
            self.view.addItems(names)
        finally:
            self.view.blockSignals(blocked)
        self.caption.setText(f"{self.title} ({len(names)})" if names else self.title)
        if self.on_change is not None:
            self.on_change()

    def _current(self, name: Any) -> None:
        if name and self.on_current is not None:
            self.on_current(str(name))


class MasterInput(Owned):
    """The masters a tool works on.

    The highlighted master is ``current()``: the preview shows it. ``names()``
    are the masters the tool changes. ``mode`` says how the user chooses them:
    ``"ticks"``: the ticked ones; ``"one"``: the highlighted one;
    ``"one or all"``: the highlighted one, or every one with "All masters".
    """

    def __init__(
        self,
        parent: Any = None,
        *,
        masters: Sequence[str] = (),
        mode: str = "ticks",
        on_change: Callable[[], Any] | None = None,
        on_current: Callable[[str], Any] | None = None,
        title: str = "Masters",
        start: str = "current",
    ):
        super().__init__(parent)
        if mode not in MASTER_HELP:
            raise ValueError(f"mode must be one of {tuple(MASTER_HELP)}, not {mode!r}")
        if start not in ("current", "none"):
            raise ValueError(f"start must be 'current' or 'none', not {start!r}")
        self.mode, self.ticks = mode, mode == "ticks"
        self.start = start  # what ``follow`` ticks the first time
        self.on_change, self.on_current = on_change, on_current
        self._filling = False
        self._followed: str | None = None  # the master the font had at the last fill
        self.caption = QtGui.QLabel(title, self.widget)
        self.all_box = QtGui.QCheckBox("All masters", self.widget)
        self.all_box.setAccessibleName("All masters")
        self.view = QtGui.QListWidget(self.widget)
        self.view.setAccessibleName(title)
        set_help(self.view, title, MASTER_HELP[mode])
        set_help(
            self.all_box,
            "All masters",
            "Ticks or clears every master."
            if self.ticks
            else "Works on every master. The highlighted one stays in the preview.",
        )
        self.layout.addWidget(self.caption)
        self.layout.addWidget(self.view, 1)
        self.layout.addWidget(self.all_box)
        self.layout.addStretch(0)  # a short list leaves its room here, not in the caption
        self.caption.setSizePolicy(QtGui.QSizePolicy.Preferred, QtGui.QSizePolicy.Fixed)
        self.all_box.setVisible(mode != "one")
        self.connect(self.view.itemChanged, lambda *args: self._ticked())
        self.connect(self.view.currentTextChanged, self._current)
        self.connect(self.all_box.toggled, lambda *args: self._all_toggled())
        if masters:
            self.set_masters(masters)

    def _items(self) -> list[Any]:
        return [self.view.item(i) for i in range(value(self.view, "count"))]

    def all_names(self) -> list[str]:
        return [str(value(item, "text")) for item in self._items()]

    def set_masters(
        self,
        masters: Sequence[str],
        current: str | None = None,
        ticked: Sequence[str] | None = None,
    ) -> None:
        """Fill the list. By default only the current master is ticked."""
        masters = [str(name) for name in masters]
        current = current if current in masters else (masters[0] if masters else None)
        chosen = {current} if ticked is None else set(ticked)
        self._filling = True
        try:
            self.view.clear()
            for name in masters:
                item = QtGui.QListWidgetItem(name)
                if self.ticks:
                    item.setFlags(
                        QtCore.Qt.ItemIsUserCheckable
                        | QtCore.Qt.ItemIsEnabled
                        | QtCore.Qt.ItemIsSelectable
                    )
                    item.setCheckState(
                        QtCore.Qt.Checked if name in chosen else QtCore.Qt.Unchecked
                    )
                self.view.addItem(item)
            if current is not None:
                self.view.setCurrentRow(masters.index(current))
        finally:
            self._filling = False
        self._show_all()
        self._fit_height()

    def follow(self, masters: Sequence[str], current: str | None) -> None:
        """Fill the list again after Refresh and keep what the user chose.

        A list the user left alone follows ``current``, the master of the font.
        No ticks stay no ticks, and all ticks stay all when the font gets a master.
        """
        masters = [str(name) for name in masters]
        shown, ticked, every = self.current(), self.names(), self.every()
        if shown == self._followed or shown not in masters:
            shown = current
        before = self.all_names()
        kept = [name for name in ticked if name in masters]
        if not before and self.start == "none":
            kept = []
        elif self.ticks and len(before) > 1 and ticked == before:
            kept = masters
        elif every or not before or kept == [self._followed] or (ticked and not kept):
            kept = [current] if current else []
        self.set_masters(masters, shown, kept)
        self._followed = current

    def _fit_height(self) -> None:
        """No taller than the masters need, so that the glyph list gets the space."""
        rows = min(max(value(self.view, "count"), 2), MASTER_ROWS)
        frame = 2 * value(self.view, "frameWidth")
        height = max(self.view.sizeHintForRow(0), 16) * rows + frame + SPACING
        self.view.setMaximumHeight(height)
        self.view.setMinimumHeight(min(height, 3 * height // rows))

    def current(self) -> str | None:
        item = self.view.currentItem()
        return None if item is None else str(value(item, "text"))

    def set_current(self, name: str) -> bool:
        """Highlight ``name``; False when the font has no such master."""
        known = self.all_names()
        if name in known:
            self.view.setCurrentRow(known.index(name))
        return name in known

    def names(self) -> list[str]:
        """The masters to change; see ``mode`` in the class text."""
        if self.every():
            return self.all_names()
        if not self.ticks:
            return [name for name in (self.current(),) if name]
        return [
            str(value(item, "text"))
            for item in self._items()
            if value(item, "checkState") == QtCore.Qt.Checked
        ]

    def tick(self, names: Sequence[str]) -> None:
        """Tick exactly ``names``; ``on_change`` runs once."""
        wanted = set(names)
        self._filling = True
        try:
            for item in self._items():
                on = str(value(item, "text")) in wanted
                item.setCheckState(QtCore.Qt.Checked if on else QtCore.Qt.Unchecked)
        finally:
            self._filling = False
        self._ticked()

    def every(self) -> bool:
        """True when "All masters" is on and the list has no ticks of its own."""
        return self.mode == "one or all" and bool(value(self.all_box, "isChecked"))

    def _all_toggled(self) -> None:
        if self._filling:
            return
        if self.ticks:
            self.tick(self.all_names() if value(self.all_box, "isChecked") else ())
        elif self.on_change is not None:
            self.on_change()

    def _show_all(self) -> None:
        if not self.ticks:
            return
        self._filling = True
        try:
            self.all_box.setChecked(
                bool(self._items()) and self.names() == self.all_names()
            )
        finally:
            self._filling = False

    def _ticked(self) -> None:
        if self._filling:
            return
        self._show_all()
        if self.on_change is not None:
            self.on_change()

    def _current(self, name: Any) -> None:
        if self._filling or not name:
            return
        if self.on_current is not None:
            self.on_current(str(name))
        if not self.ticks and not self.every() and self.on_change is not None:
            self.on_change()


def selected_names() -> list[str]:
    """Names of the glyphs selected in the Font window."""
    from fontlabapp.core.scripting import names_selected_names

    return names_selected_names()
