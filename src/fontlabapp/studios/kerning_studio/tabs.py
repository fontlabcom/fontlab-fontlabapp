# this_file: src/fontlabapp/studios/kerning_studio/tabs.py
# SPDX-License-Identifier: Apache-2.0
"""The four Kerning Studio tabs: Text pairs, Glyph pairs, Groups and Tighten.

What: each tab is a plain Qt widget over the shared ``Studio`` state. Lists
use the shared sortable ``GlyphTable``; choosing a row updates the TMetrics
preview (contract §1.8). Buttons name their action. Groups is read-only.
Why: one window replaces seven Scriptmix kerning scripts (Phase D A1).
Used by ``fontlabapp.studios.kerning_studio`` (tab builders and ``show``).
"""

from collections.abc import Callable, Sequence
from typing import Any

from PythonQt import QtCore, QtGui

import fontlabapp.fontui as fontui

from fontlabapp.qt.help import escape_help, set_help
from fontlabapp.ui import FlyPage

from .._kerning_ui import (
    NUMBER_WIDTH,
    bar_button,
    combo,
    get,
    line_edit,
    number_field,
    row as field_row,
    spin,
)
from .._kerning_ui import button as _button
from . import model
from .model import Pair, display
from .session import APP, NO_FONT, Studio, pair_text

NUDGES = (-10, -5, -1, 1, 5, 10)
GRID_WIDTH = 560  # space for three master names and their value fields


GLYPH_HELP = "Type a glyph name and press Return to list its pairs, including those of its kerning classes."


def _names(text: str) -> list[str]:
    return [name for name in text.replace("/", " ").split() if name]


def _preview_text(pair: Pair) -> str | None:
    """``/left/right`` for two glyphs; None when a side is a group."""
    if any(model.is_group(side) for side in pair):
        return None
    return "/" + "/".join(pair)


class Tab:
    """A tab widget bound to the studio; ``refresh`` runs after every reload."""

    def __init__(self, studio: Studio, page: Any = None) -> None:
        self.studio = studio
        self.page = page or FlyPage(None, say=studio.say)
        self.widget, self.layout = self.page.widget, self.page.process
        #: Buttons of the tab for the action bar.
        self.bar_more: list[Any] = []
        self.action_buttons: list[Any] = []
        studio.views.append(self.refresh)

    def action(
        self, layout: Any, title: str, slot: Callable[[], Any], help: str
    ) -> None:
        when = (
            "Use Apply Changes to write the preview in one Undo step."
            if hasattr(self.studio, "accepted")
            else "Changes the font immediately in one Undo step."
        )
        self.action_buttons.append(
            _button(self.widget, layout, title, slot, help=f"{help} {when}")
        )

    def bar_action(self, title: str, slot: Callable[[], Any], help: str) -> Any:
        """``action`` for the action bar."""
        holder = QtGui.QHBoxLayout()
        self.action(holder, title, slot, help)
        button = self.action_buttons[-1]
        holder.removeWidget(button)
        button.hide()
        self.bar_more.append(button)
        return button

    def input_button(self, title: str, slot: Callable[[], Any], help: str) -> Any:
        """A button under the field it belongs to, in the left area."""
        return _button(self.widget, self.page.inputs, title, slot, help=help)

    def refresh(self) -> None:  # pragma: no cover - overridden
        pass

    def preview_text(self, text: str | None) -> None:
        if text and self.studio.preview is not None:
            self.studio.preview.set_text(text)


class PairTab(Tab):
    """A pair table with one value column per master, and the pair edit controls."""

    FIRST = "Pair"

    def __init__(self, studio: Studio) -> None:
        super().__init__(studio)
        self.pairs: dict[str, Pair] = {}
        self.selected: Pair | None = None
        self.table: Any = None
        self.columns: tuple[str, ...] = ()
        self.grid: dict[str, Any] = {}
        self.table_box = QtGui.QVBoxLayout()
        self.layout.addLayout(self.table_box, 1)
        self._controls()

    def _controls(self) -> None:
        inputs = self.page.inputs
        self.master_box = field_row(
            self.widget,
            inputs,
            "Master",
            combo(self.widget, [], self._master_changed),
            "Choose the master for the preview and single-master changes. The grid and Delete affect all masters.",
        )
        self.write_note = QtGui.QLabel("", self.widget)
        self.write_note.setWordWrap(True)
        inputs.addWidget(self.write_note)
        inputs.addStretch(1)
        self.bar_action(
            "Delete in all masters",
            self.delete,
            "Removes the chosen pair in every master. Where classes exist, removes class kerning and keeps exceptions.",
        )
        edit = QtGui.QHBoxLayout()
        self.value_field = number_field(
            self.widget,
            edit,
            "Value",
            "0",
            "Kerning for the chosen pair in font units. Negative values bring glyphs closer. Editing a class pair affects its other members too.",
        )
        self.action(
            edit,
            "Set pair",
            self.set_value,
            "Sets the chosen pair to this value in the selected master. Uses the existing exception or the class pair where available.",
        )
        self.extra_buttons(edit)
        self.action(
            edit,
            "Kern to max",
            self.kern_to_max,
            "Sets kerning for two glyphs in the selected master to minus half the narrower advance, rounded towards zero. This can change a class pair.",
        )
        edit.addStretch(1)
        self.layout.addLayout(edit)
        self.grid_box = QtGui.QScrollArea(self.widget)
        self.grid_box.setFrameShape(QtGui.QFrame.NoFrame)
        self.grid_box.setWidgetResizable(True)
        self.layout.addWidget(self.grid_box)
        steps = QtGui.QHBoxLayout()
        self.action(
            steps,
            "Set all masters",
            self.set_grid,
            "Uses the grid values for the chosen pair across masters. A blank deletes kerning in that master, including a class value if inherited.",
        )
        for step in NUDGES:
            self.action(
                steps,
                f"{step:+d}",
                lambda step=step: self.nudge(step),
                f"Adds {step:+d} font units to the chosen pair in the selected master. A class change also affects other members.",
            )
        steps.addStretch(1)
        self.layout.addLayout(steps)

    def extra_buttons(self, layout: Any) -> None:
        """Hook for tab-specific buttons on the value row."""

    # Table -----------------------------------------------------------------
    def empty_hint(self) -> str:
        return "Enter two adjacent glyphs and choose Show pairs."

    def rows(self) -> list[Pair]:  # pragma: no cover - overridden
        return []

    def refresh(self) -> None:
        studio = self.studio
        masters = tuple(studio.masters)
        self.master_box.blockSignals(True)
        self.master_box.clear()
        self.master_box.addItems(list(masters))
        if studio.master in masters:
            self.master_box.setCurrentIndex(masters.index(studio.master))
        self.master_box.blockSignals(False)
        self.write_note.setText(
            f"Editing {studio.master}." if studio.master else NO_FONT
        )
        columns = (self.FIRST, *masters, "Value from")
        if columns != self.columns:
            self._build_grid(masters)
            if self.table is not None:
                self.table.close()
            self.table = fontui.glyph_table(list(columns), self.widget)
            set_help(
                self.table.view,
                "Kerning pairs",
                "Choose a pair to fill the value fields in font units. The last column shows which glyph or class pair supplies the value in the selected master.",
            )
            self.table.row_selected.connect(self.row_chosen)
            self.table_box.addWidget(studio.shell.embed(self.table))
            self.columns = columns
        self.pairs = {}
        records = []
        try:
            for key in self.rows():
                text = pair_text(*key)
                values = [self.cell(master, key) for master in masters]
                found = (
                    studio.value(studio.master, *key)[1]
                    if studio.master in studio.masters
                    else None
                )
                records.append(
                    (
                        text,
                        studio.master,
                        (*values, pair_text(*found) if found else "none"),
                    )
                )
                self.pairs[text] = key
        except ValueError as error:
            studio.say(f"{APP}: {error}")
            self.pairs, records = {}, []
        self.table.set_rows(records)
        if not records and studio.master:
            self.write_note.setText(self.empty_hint())
        if self.selected is not None:
            self.table.select(pair_text(*self.selected))

    def cell(self, master: str, key: Pair) -> Any:
        return self.studio.value(master, *key)[0]

    def _build_grid(self, masters: Sequence[str]) -> None:
        """One value field per master: the Pair Editor grid (blank deletes that master's record)."""
        self.grid_widget = QtGui.QWidget(self.grid_box)
        cells = QtGui.QGridLayout(self.grid_widget)
        cells.setContentsMargins(0, 0, 0, 0)
        controls = []
        widths = [0, 0, 0]
        self.grid = {}
        for index, master in enumerate(masters):
            field = line_edit(self.grid_widget, placeholder="none")
            field.setFixedWidth(NUMBER_WIDTH)
            field.setAccessibleName(master)
            self.grid[master] = field
            label = QtGui.QLabel(master.replace("&", "&&"), self.grid_widget)
            label.setTextFormat(QtCore.Qt.PlainText)
            label.setBuddy(field)
            width = get(get(label.sizeHint).width)
            label.setMinimumWidth(width)
            widths[index % 3] = max(widths[index % 3], width)
            controls.append((label, field))
            set_help(
                field,
                escape_help(master),
                "Kerning for the chosen pair in this master, in font units. Set all masters deletes a blank entry and keeps an explicit zero.",
                label=label,
            )
        needed = sum(widths) + 3 * NUMBER_WIDTH + 5 * get(cells.horizontalSpacing)
        columns = 3 if needed <= GRID_WIDTH else 2
        for index, (label, field) in enumerate(controls):
            row, col = divmod(index, columns)
            cells.addWidget(label, row, 2 * col)
            cells.addWidget(field, row, 2 * col + 1)
        self.grid_box.setWidget(self.grid_widget)

    def _fill_grid(self, pair: Pair) -> None:
        for master, field in self.grid.items():
            value, key = self.studio.value(master, *pair)
            field.setText(f"{value:g}" if key is not None else "")

    def row_chosen(self, text: str, _layer: Any = None) -> None:
        pair = self.pairs.get(text)
        if pair is None:
            return
        self.selected = pair
        if self.studio.master in self.studio.masters:
            self.value_field.setText(
                f"{self.studio.value(self.studio.master, *pair)[0]:g}"
            )
        self._fill_grid(pair)
        preview = self.studio.preview
        if preview is not None and not any(model.is_group(side) for side in pair):
            preview.highlight_pair(*pair)

    def _master_changed(self) -> None:
        name = self.master_box.currentText
        name = name() if callable(name) else name
        if name and name != self.studio.master:
            self.studio.choose_master(name)
            self.refresh()

    # Actions ---------------------------------------------------------------
    def _pair(self) -> Pair | None:
        if self.selected is None:
            self.studio.say(f"{APP}: Choose a pair in the list first.")
        return self.selected

    def _value(self) -> float | None:
        text = self.value_field.text
        text = text() if callable(text) else text
        try:
            return float(text)
        except (TypeError, ValueError):
            self.studio.say(f"{APP}: Enter a number for the kerning value.")
            return None

    def set_value(self) -> bool:
        pair, value = self._pair(), self._value()
        return (
            pair is not None
            and value is not None
            and self.studio.set_pair(*pair, value)
        )

    def set_grid(self) -> bool:
        """Write each master's grid cell in one Undo step; a blank cell deletes that master's record."""
        pair = self._pair()
        if pair is None:
            return False
        values: dict[str, float | None] = {}
        for master, field in self.grid.items():
            text = field.text
            text = (text() if callable(text) else text).strip()
            try:
                values[master] = float(text) if text else None
            except ValueError:
                self.studio.say(f"{APP}: Enter a number or leave blank for {master}.")
                return False
        return self.studio.set_grid(*pair, values)

    def nudge(self, step: float) -> bool:
        pair = self._pair()
        return pair is not None and self.studio.nudge(*pair, step)

    def kern_to_max(self) -> bool:
        pair = self._pair()
        return pair is not None and self.studio.kern_to_max(*pair)

    def delete(self) -> bool:
        pair = self._pair()
        return pair is not None and self.studio.delete([pair])


class TextPairsTab(PairTab):
    """Pairs From Text + Text Preview: type text, see and set its adjacent pairs."""

    def __init__(self, studio: Studio) -> None:
        self.initial = tuple(studio.selection)
        initial = "".join(f"/{name}" for name in self.initial)
        super().__init__(studio)
        row = QtGui.QHBoxLayout()
        self.text_field = field_row(
            self.widget,
            row,
            "Text",
            line_edit(self.widget, initial, "Type text or /A/V"),
            "Starts with up to 60 selected glyphs. Enter text or names such as /A/V and press Return. Spaces break pairs.",
        )
        self.text: str | None = None  # Use the original selection until the first edit.
        self.text_field.textChanged.connect(self._edited)
        self.text_field.returnPressed.connect(lambda *args: self.show_text())
        self.page.inputs.insertLayout(0, row)
        show = self.input_button(
            "Show pairs",
            self.show_text,
            "Previews the text and lists each adjacent pair once, with kerning for every master.",
        )
        self.page.inputs.insertWidget(1, show)

    def extra_buttons(self, layout: Any) -> None:
        self.action(
            layout,
            "Set all pairs",
            self.set_all,
            "Uses this value for every pair in the text on the selected master, including filtered rows. Class edits may affect other pairs.",
        )

    def _edited(self, *args: Any) -> None:
        self.text = ""
        self.selected = None
        self.refresh()

    def refresh(self) -> None:
        super().refresh()
        for button in self.action_buttons:
            button.setEnabled(bool(self.pairs))

    def show_text(self, text: str | None = None) -> None:
        if text is not None:
            self.text_field.setText(text)
        self.text = get(self.text_field.text)
        self.preview_text(self.text)
        self.refresh()

    def rows(self) -> list[Pair]:
        if self.text is None:
            return model.text_pairs([self.initial])
        font = self.studio.font()
        if font is None or not self.text:
            return []
        return model.text_pairs(
            model.parse_text(self.text, lambda: self.studio.cmap(font))
        )

    def set_all(self) -> bool:
        value = self._value()
        pairs = list(self.pairs.values())
        if value is None:
            return False
        if not pairs:
            self.studio.say(f"{APP}: Type text with at least one pair first.")
            return False
        subject = ", ".join(pair_text(*pair) for pair in pairs)
        return self.studio.set_pairs(
            "kerning", subject, [(*pair, value) for pair in pairs]
        )


class GlyphPairsTab(PairTab):
    """Pair Editor: every record involving one glyph, one column per master."""

    def __init__(self, studio: Studio) -> None:
        self.glyph = studio.selection[0] if studio.selection else ""
        super().__init__(studio)
        row = QtGui.QHBoxLayout()
        self.glyph_field = field_row(
            self.widget,
            row,
            "Glyph",
            line_edit(self.widget, self.glyph, "Enter a glyph name"),
            GLYPH_HELP,
        )
        self.glyph_field.returnPressed.connect(lambda *args: self.show_glyph())
        self.page.inputs.insertLayout(0, row)
        show = self.input_button(
            "Show pairs",
            self.show_glyph,
            "Lists the glyph’s pairs as first or second partner in any master. Blank cells mean the pair has no entry in that master.",
        )
        self.page.inputs.insertWidget(1, show)

    def show_glyph(self, glyph: str | None = None) -> None:
        if glyph is None:
            glyph = self.glyph_field.text
            glyph = glyph() if callable(glyph) else glyph
        self.glyph = glyph.strip()
        self.refresh()

    def empty_hint(self) -> str:
        return (
            "No pairs for this glyph."
            if self.glyph
            else "Enter a glyph name and choose Show pairs."
        )

    def rows(self) -> list[Pair]:
        return model.glyph_pairs(self.studio.masters, self.glyph) if self.glyph else []

    def cell(self, master: str, key: Pair) -> Any:
        value = self.studio.masters[master].pairs.get(key)
        return "" if value is None else value

    def row_chosen(self, text: str, _layer: Any = None) -> None:
        super().row_chosen(text, _layer)
        pair = self.pairs.get(text)
        if pair is not None:
            self.preview_text(_preview_text(pair))


class GroupsTab(Tab):
    """Same Kerning Groups (read-only): a glyph's left and right group peers."""

    def __init__(self, studio: Studio, page: Any = None) -> None:
        super().__init__(studio, page)
        self.glyph = studio.selection[0] if studio.selection else ""
        row = QtGui.QHBoxLayout()
        self.glyph_field = field_row(
            self.widget,
            row,
            "Glyph",
            line_edit(self.widget, self.glyph, "Enter a glyph name"),
            "Type a glyph name and press Return to find other glyphs in its kerning classes on this master.",
        )
        self.glyph_field.returnPressed.connect(lambda *args: self.show_glyph())
        self.page.inputs.addLayout(row)
        self.input_button(
            "Show classes",
            self.show_glyph,
            "Lists the other glyphs that share left or right kerning with this glyph in the current master.",
        )
        self.page.inputs.addStretch(1)
        self.table = fontui.glyph_table(
            ["Glyph", "Side", "Class", "Other glyphs"], self.widget
        )
        set_help(
            self.table.view,
            "Shared classes",
            "Choose a row to preview this glyph and the other class members. L and R mark the side where they share kerning.",
        )
        self.table.row_selected.connect(self.row_chosen)
        self.layout.addWidget(studio.shell.embed(self.table), 1)
        self.hint = QtGui.QLabel(self.widget)
        self.hint.setWordWrap(True)
        self.layout.addWidget(self.hint)
        self.peers: dict[str, list[str]] = {}
        self.message = ""

    def show_glyph(self, glyph: str | None = None) -> None:
        if glyph is None:
            glyph = self.glyph_field.text
            glyph = glyph() if callable(glyph) else glyph
        self.glyph = glyph.strip()
        self.refresh()
        if self.message:
            self.studio.say(self.message)

    def _order(self) -> list[str]:
        font = self.studio.font()
        return self.studio.order(font) if font is not None else []

    def refresh(self) -> None:
        rows, self.peers, self.message = [], {}, ""
        glyph, data = self.glyph, self.studio.masters.get(self.studio.master or "")
        if not glyph or data is None:
            self.table.set_rows([])
            self.hint.setText(
                NO_FONT
                if data is None
                else "Enter a glyph name and choose Show classes."
            )
            return
        try:
            peers = model.group_peers(data.groups, glyph, self._order())
            kern1, kern2 = model.side_groups(data.groups, glyph)
        except ValueError as error:
            self.table.set_rows([])
            self.message = f"Check the kerning classes. {error}"
            self.hint.setText(self.message)
            return
        for side, group in (("L", kern2), ("R", kern1)):
            if group and peers[side]:
                key = f"{glyph} {side}"
                self.peers[key] = [glyph, *peers[side]]
                rows.append(
                    (
                        key,
                        self.studio.master,
                        (side, display(group), " ".join(peers[side])),
                    )
                )
        self.table.set_rows(rows)
        if not rows:
            self.message = "No other glyphs share a kerning class with this glyph."
        else:
            self.message = f"{glyph} shares kerning classes in {self.studio.master}."
        self.hint.setText("" if rows else self.message)

    def row_chosen(self, key: str, _layer: Any = None) -> None:
        names = self.peers.get(key)
        if names:
            self.preview_text("/" + "/".join(names))


class TightenTab(Tab):
    """Steal Kerning From Next Pair: match pair 1's gap to pair 2 at a height."""

    def __init__(self, studio: Studio) -> None:
        super().__init__(studio)
        row = QtGui.QHBoxLayout()
        self.glyphs_field = field_row(
            self.widget,
            self.page.inputs,
            "Glyphs",
            line_edit(
                self.widget,
                " ".join(studio.selection[:4]),
                "Enter two pairs, e.g. A V T o",
            ),
            "Starts with the first four selected glyphs. Separate four names with spaces or slashes. The first pair takes its gap from the second in the master chosen under Glyph pairs.",
        )
        self.page.inputs.addStretch(1)
        self.height_box = field_row(
            self.widget,
            row,
            "Height",
            spin(self.widget, -10000, 10000, 0, decimals=2),
            "Height above the baseline in font units where the outlines are compared. Starts at half the x-height when available.",
        )
        row.addStretch(1)
        self.layout.addLayout(row)
        measure = bar_button(
            self.widget,
            "Measure gaps",
            self.measure,
            help="Previews both pairs and reports their unkerned gaps and the proposed kerning in font units. Leaves the font unchanged.",
        )
        self.bar_more.append(measure)
        self.bar_action(
            "Match gap",
            self.apply,
            "Matches the first pair to the second pair’s kerned gap in the selected master. A zero result removes the effective pair, which can be a class pair.",
        )
        self.layout.addStretch(1)
        self.height_set = False

    def refresh(self) -> None:
        if self.height_set:
            return
        font = self.studio.font()
        x_height = (
            getattr(getattr(font, "info", None), "xHeight", None)
            if font is not None
            else None
        )
        if isinstance(x_height, (int, float)):
            self.height_box.setValue(x_height / 2)
            self.height_set = True

    def glyphs(self) -> list[str]:
        text = self.glyphs_field.text
        return _names(text() if callable(text) else text)

    def height(self) -> float:
        value = self.height_box.value
        return float(value() if callable(value) else value)

    def measure(self) -> tuple[int, float, float] | None:
        glyphs = self.glyphs()
        try:
            value, gap1, gap2 = self.studio.steal(glyphs, self.height())
        except (ValueError, KeyError) as error:
            self.studio.say(f"{APP}: {error}")
            return None
        self.preview_text("/" + "/".join(glyphs))
        self.studio.say(
            f"Unkerned gaps: {gap1:g} and {gap2:g} units; matched kerning {value}."
        )
        return value, gap1, gap2

    def apply(self) -> bool:
        return self.studio.apply_steal(self.glyphs(), self.height())


TAB_CLASSES: Sequence[tuple[str, type[Tab]]] = (
    ("Text pairs", TextPairsTab),
    ("Glyph pairs", GlyphPairsTab),
    ("Groups", GroupsTab),
    ("Tighten", TightenTab),
)
