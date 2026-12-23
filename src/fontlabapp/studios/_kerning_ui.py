# this_file: src/fontlabapp/studios/_kerning_ui.py
# SPDX-License-Identifier: Apache-2.0
"""Qt pieces shared by the studio tabs: control factories and the kerning panels.

What: small control factories (button, check box, label, combo, spin box, number
field, form row) for every studio; ``help=`` gives a control and its label F1
help. Then ``Panel`` (a ``FlyPage`` bound to a ``studios._kerning.Tool``: masters,
sortable ``GlyphTable`` tables, status-line errors), ``CheckTable`` (a table whose
first column is ticked, for Exceptions), ``TaskPage`` (a tab that switches
between related panels), ``BarText`` (a result shown in the action bar) and ``PlanPanel``,
the dry-run-then-Apply tab of Kerning Batch: Refresh takes one kerning
snapshot and builds the plan, the table and count show exactly that plan, and
Apply writes exactly that plan with ``expected=`` the snapshot, so any outside
edit in between is refused as stale.
Used by the tab modules of ``fontlabapp.studios.kerning_browser`` and
``fontlabapp.studios.kerning_batch``.
"""

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from PythonQt import QtCore, QtGui

import fontlabapp.fontui as fontui
from fontlabapp.qt.help import set_help
from fontlabapp.ui import FlyPage

from ._kerning import ERRORS, NO_FONT, Tool

AUTO_BASES_HELP = (
    "Allows changes to bases of automatic glyphs. FontLab rebuilds those glyphs "
    "and Undo cannot restore their previous anchors and locks."
)
HINTED_HELP = (
    "Edit layers with PostScript or TrueType hints without removing the hints. "
    "Check the hints afterwards. Remove PostScript hints affects only PostScript hints."
)
READY = "Ready."  # as ``fontui.fly.READY_TEXT``
NUMBER_WIDTH = 72  # a field for one number, px
SPIN_WIDTH = 110  # a spin box with its unit, px
TABLE_WIDTH = 450  # room for the columns of a plan beside the list of masters, px
SCOPE_HELP = (
    "Choose the masters this tab works on: only the current master of the font, "
    "or every master at once."
)


def plural(count: int, word: str) -> str:
    """Format a count with a regular plural, such as 1 glyph or 2 glyphs."""
    return f"{count} {word}{'' if count == 1 else 's'}"


def get(value: Any) -> Any:
    """PythonQt exposes some getters as properties, PySide6 as methods."""
    return value() if callable(value) else value


def helped(widget: Any, title: str, text: str) -> Any:
    """``set_help`` when ``text`` is given; the title defaults to the accessible name."""
    if text:
        name = title or str(get(widget.accessibleName))
        set_help(widget, name.replace("&&", "&"), text)
    return widget


def button(
    owner: Any, layout: Any, text: str, slot: Callable[[], Any], help: str = ""
) -> Any:
    """A push button of ``layout``; ``help`` is its F1 text (what pressing it does)."""
    widget = QtGui.QPushButton(text, owner)
    widget.setAccessibleName(text)
    widget.clicked.connect(lambda *args: slot())
    layout.addWidget(widget)
    return helped(widget, text, help)


def bar_button(
    owner: Any, text: str, slot: Callable[[], Any], help: str = ""
) -> Any:
    """A push button for the action bar; ``set_actions(more=)`` places it."""
    widget = QtGui.QPushButton(text, owner)
    widget.setAccessibleName(text)
    widget.clicked.connect(lambda *args: slot())
    widget.hide()
    return helped(widget, text, help)


def check(
    owner: Any,
    layout: Any,
    text: str,
    checked: bool,
    slot: Callable[[], Any] | None = None,
    help: str = "",
) -> Any:
    box = QtGui.QCheckBox(text, owner)
    box.setAccessibleName(text)
    box.setChecked(checked)
    if slot is not None:
        box.toggled.connect(lambda *args: slot())
    layout.addWidget(box)
    return helped(box, text, help)


def label(owner: Any, layout: Any, text: str = "") -> Any:
    widget = QtGui.QLabel(text, owner)
    widget.setWordWrap(True)
    layout.addWidget(widget)
    return widget


def note(owner: Any, layout: Any, text: str = "") -> Any:
    """A line of text that takes no room while it is empty."""

    class Note(QtGui.QLabel):
        def setText(self, text: str) -> None:  # noqa: N802 - Qt name
            QtGui.QLabel.setText(self, text)
            self.show() if text else self.hide()

    widget = Note(owner)
    widget.setWordWrap(True)
    layout.addWidget(widget)
    widget.setText(text)
    return widget


def row(
    owner: Any, layout: Any, text: str, widget: Any, help: str = "", title: str = ""
) -> Any:
    """``text`` then ``widget`` on one line; ``help`` is the F1 text of both.

    ``layout`` may be a horizontal row that already holds other fields: the
    pair is then added to it. Text fields and lists stretch, number fields and
    combos keep the width of their content.
    """
    line = layout
    if not isinstance(layout, QtGui.QHBoxLayout):
        line = QtGui.QHBoxLayout()
        layout.addLayout(line)
    caption = QtGui.QLabel(text, owner)
    caption.setBuddy(widget)
    line.addWidget(caption)
    line.addWidget(widget)
    widget.setAccessibleName(text)
    return helped(widget, title or text, help)


def combo(
    owner: Any,
    items: Sequence[str],
    slot: Callable[[], Any] | None = None,
    title: str = "",
    help: str = "",
) -> Any:
    box = QtGui.QComboBox(owner)
    for item in items:
        box.addItem(item)
    if slot is not None:
        box.currentIndexChanged.connect(lambda *args: slot())
    return helped(box, title, help)


def spin(
    owner: Any,
    low: float,
    high: float,
    value: float,
    *,
    suffix: str = "",
    prefix: str = "",
    decimals: int = 0,
    slot: Callable[[], Any] | None = None,
    title: str = "",
    help: str = "",
) -> Any:
    box = QtGui.QDoubleSpinBox(owner) if decimals else QtGui.QSpinBox(owner)
    if decimals:
        box.setDecimals(decimals)
    box.setRange(low, high)
    box.setValue(value)
    box.setSuffix(suffix)
    box.setPrefix(prefix)
    box.setMaximumWidth(SPIN_WIDTH)
    if slot is not None:
        box.valueChanged.connect(lambda *args: slot())
    return helped(box, title, help)


def line_edit(
    owner: Any,
    text: str = "",
    placeholder: str = "",
    slot: Callable[[], Any] | None = None,
    title: str = "",
    help: str = "",
) -> Any:
    edit = QtGui.QLineEdit(owner)
    if text:
        edit.setText(text)
    edit.setPlaceholderText(placeholder)
    edit.setAccessibleName(placeholder or text)
    if slot is not None:
        edit.textChanged.connect(lambda *args: slot())
    return helped(edit, title, help)


def debounce_text(
    owner: Any,
    fields: Sequence[Any],
    invalidate: Callable[[], None],
    refresh: Callable[[], None],
) -> Any:
    """Disarm the old plan immediately. Rebuild once after typing or on Return."""
    timer = QtCore.QTimer(owner.widget)
    timer.setSingleShot(True)

    def edited(*args: Any) -> None:
        invalidate()
        timer.start(250)

    def finish(*args: Any) -> None:
        if timer.isActive():
            timer.stop()
            refresh()

    owner.connect(timer.timeout, refresh)
    for field in fields:
        owner.connect(field.textChanged, edited)
        if hasattr(field, "editingFinished"):
            owner.connect(field.editingFinished, finish)
    return timer


class GlyphTargets:
    """Keep the original Font window selection until the glyph field is edited."""

    LIMIT = 2**31 - 1
    ERROR = "The glyph list does not match the selection. Writing is disabled. Edit the list or use the font selection again."

    def __init__(self, field: Any, say: Callable[[str], None]) -> None:
        self.field = field
        self.say = say
        self.writes: list[Any] = []
        self.original: list[str] | None = None
        self.valid = True
        field.setMaxLength(self.LIMIT)
        field.textEdited.connect(self._edited)
        field.textChanged.connect(lambda *args: self._check())

    def load(self, names: Sequence[str]) -> bool:
        self.original = list(names)
        self.field.setMaxLength(self.LIMIT)
        self.field.setText(" ".join(names))
        return self._check()

    def _edited(self, *args: Any) -> None:
        self.original = None

    def _parsed(self) -> list[str]:
        return str(get(self.field.text)).replace("/", " ").replace(",", " ").split()

    def _check(self) -> bool:
        valid = get(self.field.maxLength) == self.LIMIT and (
            self.original is None or self._parsed() == self.original
        )
        if valid != self.valid:
            self.valid = valid
            for button in self.writes:
                button.setEnabled(valid)
        if not valid:
            self.say(self.ERROR)
        return valid

    def names(self) -> list[str]:
        if not self._check():
            raise ValueError(self.ERROR)
        return list(self.original) if self.original is not None else self._parsed()


def number_field(
    owner: Any, layout: Any, text: str, placeholder: str = "", help: str = ""
) -> Any:
    """A labelled text field for one number, which may stay empty; ``NUMBER_WIDTH`` wide."""
    field = QtGui.QLineEdit(owner)
    field.setPlaceholderText(placeholder)
    field.setFixedWidth(NUMBER_WIDTH)
    return row(owner, layout, text, field, help)


def apply_help(shell: Any) -> None:
    """Match the shared button's F1 title and scope to the active kerning task."""
    title = get(shell.apply_button.text)
    text = {
        "Round": "Rounds the listed kerning in the chosen masters, including filtered pairs.",
        "Scale": "Scales the listed kerning in the chosen masters, including filtered pairs.",
        "Clamp": "Limits kerning to −250 through 100 font units in all masters.",
        "Remove": "Deletes every listed pair in the chosen masters, including hidden and zero pairs.",
        "Copy": "Copies kerning to the ticked masters without asking again. Replace also removes pairs missing from the source.",
        "Add Exceptions": "Adds all proposed glyph pairs in the chosen masters, including rows beyond the first 500. Keeps the classes and existing exceptions.",
        "Remove ticked": "Deletes the ticked exceptions in the masters shown. The class pairs remain in place.",
        "Apply kerning": "Sets the previewed kerning for the selected pair in its master. Class changes affect all members.",
        "Delete in all masters": "Removes the previewed pairs across all masters, including filtered rows. Keeps more specific exceptions.",
        "Apply matched gap": "Changes kerning for the first selected pair in the shown master. Zero removes the entry shown under Pair to edit. Inherited kerning may still apply.",
        "Apply Symmetry": "Matches the listed pairs in both directions. Zero deletes both. Class changes affect every member.",
        "Apply pairs": "Writes every edited cell to its master. Clearing a cell removes the pair there.",
    }.get(title, "Applies the previewed changes to the font.")
    set_help(
        shell.apply_button, title, f"{text} Undo all these changes with Edit > Undo."
    )


def follow_apply_help(shell: Any) -> None:
    """AppShell updates the button text when a tab changes."""
    shell.connect(shell.tabs.currentChanged, lambda *args: apply_help(shell))
    apply_help(shell)


def activate(shell: Any) -> bool:
    """Run ``activated`` of the panel the window shows; True when it filled the preview."""
    tool = getattr(shell, "kerning_tool", None)
    panels = [view.__self__ for view in getattr(tool, "views", ())]
    return any([bool(panel.activated()) for panel in panels if panel.active()])


def reloader(shell: Any, tool: Tool) -> Callable[[], Any]:
    """Refresh of the bar: read every tab again; only the visible one says its result."""

    def reload() -> Any:
        tool.status = ""
        return tool.reload()

    return reload


class TaskPage(FlyPage):
    """One tab for related panels. A combo at the top of each panel's settings switches.

    Every panel keeps its own ``FlyPage``, so its areas, settings and action bar
    come and go with it: ``areas``, ``inputs``, ``process`` and ``extras`` are
    those of the visible panel. ``pages`` maps the title of each task to the
    widget of its panel, after ``set_actions`` for that widget. Every task keeps
    its own text in the action bar, as the tabs do.
    """

    def __init__(self, shell: Any, label: str, pages: dict[str, Any], help: str):
        super().__init__(None, say=shell.set_status)
        self.shell = shell
        self.stack = QtGui.QStackedWidget(self.widget)
        self.process.addWidget(self.stack, 1)
        self.owners: list[Any] = []
        self.selectors: list[Any] = []
        self.texts: dict[int, str] = {}  # the last bar text of each hidden task
        self.on_shown = self._shown
        for widget in pages.values():
            widget.layout().setContentsMargins(0, 0, 0, 0)  # this tab has the margin
            self.stack.addWidget(widget)
            owner = widget._owner_ref()
            owner.on_areas_changed = self._areas_changed  # also keeps this owner alive
            self.embed(owner)
            self.owners.append(owner)
            line = QtGui.QHBoxLayout()
            owner.process.insertLayout(0, line)
            box = combo(widget, list(pages))
            self.selectors.append(row(widget, line, label, box, help))
            line.addStretch(1)
            self.connect(box.currentIndexChanged, lambda *a, b=box: self._chosen(b))
        self.choose(0)

    def _areas_changed(self) -> None:
        self.shell._tab_changed()

    def _shown(self) -> None:
        """The user opened this tab or another task of it."""
        shown = self.owners[get(self.stack.currentIndex)].on_shown
        if shown is not None:
            shown()

    def _chosen(self, box: Any) -> None:
        shell, index = self.shell, get(box.currentIndex)
        if get(shell.tabs.currentWidget) != self.widget:
            self.choose(index)
            return
        self.texts[get(self.stack.currentIndex)] = shell.status_of() or ""
        shell.set_status(self.texts.get(index, ""))
        self.choose(index)
        self._shown()
        if not shell.status_of():
            shell.set_status(READY if shell._has_font() else NO_FONT)

    def choose(self, index: int) -> None:
        shell = self.shell
        for box in self.selectors:
            blocked = box.blockSignals(True)
            box.setCurrentIndex(index)
            box.blockSignals(blocked)
        self.stack.setCurrentIndex(index)
        self.areas = self.owners[index].areas
        shell._actions[self.widget] = shell._actions[self.owners[index].widget]
        shell._tab_changed()
        apply_help(shell)


def task_page(shell: Any, label: str, pages: dict[str, Any], help: str) -> Any:
    """Group related panels in one tab, keeping the visible panel's footer actions."""
    return TaskPage(shell, label, pages, help).widget


def clipboard(text: str) -> None:
    QtGui.QApplication.clipboard().setText(text)


class BarText:
    """The result line of a panel, with the ``setText`` and ``text`` of a label.

    The action bar shows it while the panel is the visible one. Every panel
    plans after a reload, so a hidden one only remembers its text. While it is
    empty, the bar shows the note of the panel or "Ready.".
    """

    def __init__(self, panel: Any) -> None:
        self.panel = panel
        self._text = ""

    def text(self) -> str:
        return self._text

    def setText(self, text: str) -> None:  # noqa: N802 - as a QLabel
        self._text = text
        self.show()

    def clear(self) -> None:
        self._text = ""

    def show(self) -> None:
        if self.panel.active():
            self.panel.tool.say(self._text or self.panel.bar_text())


class CountText(BarText):
    """The count line of an edit tab: it must not replace the message of an action.

    The bar shows it when it changes. ``tool.status``, the last message of an
    action, stays as it is.
    """

    def keep(self, text: str) -> None:
        """Remember ``text`` without replacing the message the bar shows."""
        self._text = text

    def setText(self, text: str) -> None:  # noqa: N802 - as a QLabel
        if text != self._text:
            self._text = text
            self.show()

    def show(self) -> None:
        if self.panel.active():
            text = self._text or self.panel.bar_text()
            self.panel.tool.shell.set_status(text)


class Panel:
    """A ``FlyPage`` bound to the tool; ``refresh`` runs after every reload.

    ``self.layout`` is the middle area. ``self.page.inputs`` and
    ``self.page.extras`` are the areas at its sides.
    """

    #: True shows ``subtitle``, the result of the tab, in the action bar.
    BAR_STATUS = False
    #: True keeps ``subtitle`` from replacing the message of an action.
    QUIET_SUBTITLE = False
    #: Buttons of the tab for the action bar; the last one is the blue one.
    bar_buttons: tuple = ()
    #: The blue button when the tab has no ``bar_buttons``.
    primary: str | None = "apply"
    #: The masters the tab works on, when it called ``masters_input``.
    master_input: Any = None
    _master_state: Any = None
    #: True after a read while hidden: the text the bar keeps for the tab is old.
    outdated = False
    #: Why the last read or action failed; it wins over a count when the tab opens.
    error = ""

    def __init__(self, tool: Tool) -> None:
        self.tool = tool
        self.page = FlyPage(None, say=lambda text: tool.say(text))
        self.widget, self.layout = self.page.widget, self.page.process
        if self.BAR_STATUS:
            self.subtitle = (CountText if self.QUIET_SUBTITLE else BarText)(self)
        else:
            self.subtitle = note(self.widget, self.layout)
        self.page.on_shown = lambda: self.activated()
        tool.views.append(self.reload_view)

    def masters_input(self, mode: str = "ticks", **options: Any) -> Any:
        """The masters this tab works on, in the left area; see ``MasterInput``.

        A reload fills the list; at first only the current master is chosen.
        """
        options.setdefault("on_change", self.contain(self.refresh))
        options.setdefault("on_current", self.contain(self.tool.show_master))
        self.master_input = self.page.add_masters(mode=mode, **options)
        if get(self.page.inputs.count) == 1:
            self.page.inputs.addStretch(1)  # a list alone stays at the top
        return self.master_input

    def follow_masters(self) -> None:
        """Fill the list again only when the masters or the current one changed.

        So Refresh keeps the user's choice, also when nothing is ticked. Never
        call it from ``on_change``: it would delete the item that is sending.
        """
        state = (tuple(self.tool.masters), self.tool.current)
        if state != self._master_state:
            self.master_input.follow(self.tool.masters, self.tool.current or None)
            self._master_state = state

    def chosen_masters(self) -> list[str]:
        """The masters to change; ValueError when none is ticked."""
        masters = self.master_input.names()
        if not masters:
            raise ValueError("Tick at least one master.")
        return masters

    def active(self) -> bool:
        """True while the window shows this panel."""
        shell = self.tool.shell
        actions = getattr(shell, "_actions", {})
        mine = actions.get(self.widget)
        return mine is not None and mine is actions.get(get(shell.tabs.currentWidget))

    def hidden(self) -> bool:
        """True while the window shows another panel; False before the bar knows this one."""
        shell = getattr(self.tool, "shell", None)
        return self.widget in getattr(shell, "_actions", {}) and not self.active()

    @contextmanager
    def speaking(self) -> Iterator[None]:
        """Read the font for this panel: only the visible panel writes to the action bar."""
        tool, before = self.tool, getattr(self.tool, "speaker", None)
        tool.speaker, self.error = self, ""
        self.outdated = self.outdated or self.hidden()
        try:
            yield
        finally:
            tool.speaker = before

    def own_text(self) -> str | None:
        """The current result of the panel for the action bar; None when it has no such text."""
        return self.subtitle.text() if self.BAR_STATUS else None

    def bar_text(self) -> str:
        """``own_text``, else "Ready."."""
        no_font = getattr(self.tool, "package", None) is None
        return self.own_text() or (NO_FONT if no_font else READY)

    def activated(self) -> bool:
        """The window now shows this panel; True when it filled the preview.

        A tab that has a text keeps it, unless the panel was read again while hidden.
        """
        said = self.tool.shell.status_of()
        if self.own_text() is not None and (self.outdated or not said):
            self.tool.say(self.error or self.bar_text())
        self.outdated = False
        return False

    def table(
        self,
        columns: list[str],
        slot: Callable[..., Any] | None = None,
        stretch: int = 1,
    ) -> Any:
        table = fontui.glyph_table(columns, self.widget)
        if slot is not None:
            table.row_selected.connect(slot)
        self.layout.addWidget(self.tool.shell.embed(table), stretch)
        return table

    def scope_box(
        self, layout: Any, *, plain: bool = False, title: str = "Masters"
    ) -> Any:
        """The originals' master scope combo: current master first (the default), then all."""
        box = combo(self.widget, [], self.contain(self.refresh))
        self.scope_plain = plain
        help = SCOPE_HELP
        if self.tool.app == "Kerning Studio":
            help = "Choose the master shown here or all masters. Refresh uses the master selected in Glyph pairs, which can differ from the font’s active master."
        row(self.widget, layout, title, box, help)
        return box

    def fill_scope(self, box: Any) -> None:
        tool = self.tool
        index = max(get(box.currentIndex), 0)
        box.blockSignals(True)
        box.clear()
        if self.scope_plain:
            box.addItem("Current master")
            box.addItem("All masters")
        else:
            box.addItem(f"Current master ({tool.current})")
            box.addItem(f"All masters ({len(tool.masters)})")
        box.setCurrentIndex(index)
        box.blockSignals(False)

    def refresh(self) -> None:  # pragma: no cover - overridden
        pass

    def clear(self) -> None:
        """Drop what the tab shows after a failed read, so nothing stale can be exported or written."""

    def failed(self, error: BaseException) -> None:
        """Show a read failure in the subtitle and status line instead of raising out of a Qt slot."""
        text = f"{self.tool.app}: {error}"
        self.clear()
        self.error = text
        self.subtitle.setText(text)
        self.tool.say(text)

    def discard_preview(self) -> None:
        """The "Discard preview" button of a tab whose ``refresh`` drops the plan."""
        self.refresh()
        self.tool.say("Preview discarded.")

    def reload_view(self) -> None:
        """What ``Tool.reload`` runs: ``refresh`` with read failures contained (see ``failed``)."""
        if self.master_input is not None:
            self.follow_masters()
        self.contain(self.refresh)()

    def contain(self, slot: Callable[..., Any]) -> Callable[..., Any]:
        """Wrap a refresh or widget slot: ``ERRORS`` go to ``failed``; other tabs keep refreshing."""

        def contained(*args: Any) -> Any:
            try:
                with self.speaking():
                    try:
                        return slot(*args)
                    except ERRORS as error:
                        self.failed(error)
                        return None
            finally:
                self.update_footer()

        return contained

    def update_footer(self) -> None:
        """Let the window's Apply button follow what this tab can write now."""
        update = getattr(getattr(self.tool, "shell", None), "_update_actions", None)
        if callable(update):
            update()

    def run(self, action: Callable[[], Any]) -> Any:
        """Run a button action; a refusal goes to the status line."""
        self.error = ""
        try:
            self.tool.shell.package()
            return action()
        except ERRORS as error:
            self.error = f"{self.tool.app}: {error}"
            self.tool.say(self.error)
            return None


def SortItem(text: str) -> Any:  # noqa: N802 - item factory shared with master tables
    """Keep displayed numeric text while sorting by value; load Qt only on construction."""

    class NumericItem(QtGui.QTableWidgetItem):
        def __lt__(self, other: Any) -> bool:
            try:
                return float(self.text()) < float(other.text())
            except ValueError:
                return self.text() < other.text()

    item = NumericItem(text)
    try:
        float(text)
    except ValueError:
        item.setToolTip(text)
    else:
        item.setTextAlignment(int(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter))
    return item


class CheckTable:
    """A plain table whose first column is a tick box; ``ticked()`` lists ticked row indexes."""

    def __init__(
        self,
        owner: Any,
        layout: Any,
        columns: list[str],
        slot: Callable[[], Any] | None = None,
    ) -> None:
        self.view = QtGui.QTableWidget(0, len(columns), owner)
        self.view.setHorizontalHeaderLabels(columns)
        self.view.setAccessibleName(columns[0])
        self.view.horizontalHeader().setStretchLastSection(True)
        self.view.horizontalHeader().setSectionResizeMode(QtGui.QHeaderView.Interactive)
        self.view.horizontalHeader().setSortIndicator(-1, QtCore.Qt.AscendingOrder)
        self.view.setSortingEnabled(True)
        self.view.setEditTriggers(QtGui.QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.view, 1)
        self.filling = False
        self.slot = slot
        self.view.itemChanged.connect(
            lambda *args: None if self.filling or slot is None else slot()
        )

    def set_rows(self, rows: list[tuple], checked: list[bool] | None = None) -> None:
        self.filling = True
        self.view.setSortingEnabled(False)
        self.view.setRowCount(0)
        for number, values in enumerate(rows):
            self.view.insertRow(number)
            for column, value in enumerate(values):
                item = SortItem(str(value))
                if column == 0:
                    item.setData(QtCore.Qt.UserRole, number)
                    item.setFlags(
                        QtCore.Qt.ItemIsUserCheckable
                        | QtCore.Qt.ItemIsEnabled
                        | QtCore.Qt.ItemIsSelectable
                    )
                    on = bool(checked and checked[number])
                    item.setCheckState(QtCore.Qt.Checked if on else QtCore.Qt.Unchecked)
                self.view.setItem(number, column, item)
        self.view.setSortingEnabled(True)
        self.filling = False

    def ticked(self) -> list[int]:
        return [
            self.view.item(n, 0).data(QtCore.Qt.UserRole)
            for n in range(get(self.view.rowCount))
            if self.view.item(n, 0).checkState() == QtCore.Qt.Checked
        ]

    def set_ticked(self, numbers: set[int]) -> None:
        self.filling = True
        for n in range(get(self.view.rowCount)):
            self.view.item(n, 0).setCheckState(
                QtCore.Qt.Checked
                if self.view.item(n, 0).data(QtCore.Qt.UserRole) in numbers
                else QtCore.Qt.Unchecked
            )
        self.filling = False
        if self.slot is not None:
            self.slot()

    def text(self, number: int, column: int) -> str:
        return next(
            self.view.item(row, column).text()
            for row in range(get(self.view.rowCount))
            if self.view.item(row, 0).data(QtCore.Qt.UserRole) == number
        )


class PlanPanel(Panel):
    """Kerning Batch dry run: Refresh builds one plan from one snapshot; Apply writes exactly that plan.

    Subclasses define ``build_controls(form)``, ``plan(snapshot) -> (edits, rows, status)``
    and ``result(edits) -> str``; ``ACTION`` names the Apply button and the Undo label.
    ``count`` is the summary in the action bar. ``warning`` is a line below the table.
    """

    ACTION = "Apply"
    HELP = "Choose a pair to preview its kerning in the indicated master."
    #: The Undo label's action when it differs from the button text (lower case, as the other tabs).
    UNDO = ""
    COLUMNS: tuple[str, ...] = ()
    TYPED = False

    def __init__(self, tool: Tool) -> None:
        super().__init__(tool)
        form = QtGui.QVBoxLayout()
        self.layout.addLayout(form)
        self.build_controls(form)
        self.grid = self.table(list(self.COLUMNS), self.row_chosen)
        self.grid.view.setMinimumWidth(TABLE_WIDTH)
        set_help(self.grid.view, self.ACTION, self.HELP)
        set_help(
            self.grid.filter_box,
            "Filter",
            "Find rows by name or value. Applying changes still includes hidden pairs.",
        )
        self.count = BarText(self)
        self.warning = note(self.widget, self.layout)
        #: Master and pair of the row in the preview; it is selected again after a new plan.
        self.shown: tuple | None = None
        self.snapshot: Any = None
        self.edits: dict = {}
        self.rows: list[tuple] = []

    def build_controls(self, form: Any) -> None:  # pragma: no cover - overridden
        pass

    def plan(
        self, snapshot: Any
    ) -> tuple[dict, list[tuple], str]:  # pragma: no cover - overridden
        raise NotImplementedError

    def result(self, edits: dict) -> str:  # pragma: no cover - overridden
        raise NotImplementedError

    def changed_masters(self) -> str:
        """``"Regular, Bold"``: the masters the plan changes."""
        return ", ".join(m for m, changes in self.edits.items() if changes)

    def subject(self) -> str:
        """``"kerning on Regular, Bold"``: the masters the plan changes."""
        return "kerning on " + self.changed_masters()

    def refresh(self) -> None:
        tool = self.tool
        self.snapshot, self.edits, self.rows, text = None, {}, [], NO_FONT
        warning = ""
        if tool.package is not None:
            try:
                self.before_plan()
                self.snapshot = fontui.kerning_snapshot(tool.package, typed=self.TYPED)
                self.edits, self.rows, text = self.plan(self.snapshot)
                warning = self.snapshot.ignored_note(self.edits).strip()
            except ERRORS as error:
                self.snapshot, self.edits, self.rows = None, {}, []
                text = f"{tool.app}: {error}"
        self.grid.set_rows(self.rows)
        self.warning.setText(warning)
        self.count.setText(text)
        self.update_footer()
        if self.active():
            self.show_row()

    def before_plan(self) -> None:
        """Hook for what the plan reads apart from the font, such as the selection."""

    def ready(self) -> bool:
        return any(self.edits.values())

    def changed(self) -> int:
        return sum(len(changes) for changes in self.edits.values())

    def pair_of(self, row: Any) -> tuple[str, str]:
        """The two sides of a table row; empty names for a row without a pair."""
        left, _, right = row.glyph_name.partition("  ")
        return left, right

    def row_chosen(self, name: str, master: Any) -> None:
        left, _, right = name.partition("  ")
        self.shown = (master, (left, right))
        self.tool.show_pair(left, right, master)

    def own_text(self) -> str:
        return self.count.text()

    def activated(self) -> bool:
        super().activated()
        return self.show_row()

    def show_row(self) -> bool:
        """Preview the row the user chose, else the first one with a pair; True when there is one."""
        if not self.tool.in_context:
            return False
        grid = self.grid
        found = None
        for number, row in enumerate(grid.rows):
            pair = self.pair_of(row)
            if not all(pair) or row.layer is None:
                continue
            same = (row.layer, pair) == self.shown
            if found is None or same:
                index = grid.proxy.mapFromSource(grid.model.index(number, 0))
                found = index if index.isValid() else found
            if same:
                break
        if found is None:
            return False
        if grid.current_row() is None:
            grid.view.setCurrentIndex(found)  # ``row_chosen`` fills the preview
        else:
            self.row_chosen(*grid.current_row()[:2])
        return True

    def apply(self) -> bool:
        """Write the displayed plan as one Undo step, then re-read and report."""
        edits, snapshot = self.edits, self.snapshot

        def write() -> bool:
            done = self.tool.write(
                self.UNDO or self.ACTION, self.subject(), edits, snapshot
            )
            self.tool.reload()
            self.tool.say(
                self.result(edits) + snapshot.ignored_note(edits)
                if done
                else f"{self.tool.app}: nothing changed."
            )
            return done

        done = bool(self.run(write))
        if not done:
            self.snapshot, self.edits, self.rows = None, {}, []
            self.grid.set_rows([])
            self.update_footer()
        return done


__all__ = [
    "BarText",
    "CheckTable",
    "CountText",
    "Panel",
    "PlanPanel",
    "TaskPage",
    "activate",
    "bar_button",
    "button",
    "check",
    "clipboard",
    "combo",
    "debounce_text",
    "get",
    "label",
    "line_edit",
    "note",
    "number_field",
    "plural",
    "reloader",
    "row",
    "spin",
    "task_page",
]
