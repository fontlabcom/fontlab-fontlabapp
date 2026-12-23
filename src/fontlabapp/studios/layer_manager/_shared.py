# this_file: src/fontlabapp/studios/layer_manager/_shared.py
# SPDX-License-Identifier: Apache-2.0
"""Pieces every Layer Manager tab shares: backends, the Undo label, one write route, the plan tab.

What: ``backends()`` returns ``core.scripting.layer_manager_backends()``
(tests replace it); ``Modules`` lets the verbatim originals keep reading
their module names. ``label`` builds ``"Layer Manager: <action> <subject>"``.
``commit`` is the one write route of the tabs: ``tool.shell.history`` over
explicit live layers (None when refused; the shell status says why).
``PlanTab`` is the host-mode form of the originals' panels: the tab's
controls, a sortable ``GlyphTable`` dry run (a row choice shows that glyph
and layer in the TGlyph preview), a status line, "Use selection" (reads
the selection of the opening font) and one explicit verb button. Apply
plans again from the bound font and refuses a plan that differs from the
list on screen (``STALE``), then writes. Used by
``fontlabapp.studios.layer_manager``.
"""

from collections.abc import Callable, Iterable, Sequence
from time import monotonic
from typing import Any, NamedTuple

from PythonQt import QtCore, QtGui

from fontlabapp.core import linked_metrics as links
from fontlabapp.core.scripting import layer_manager_backends

from .._kerning import ERRORS, NO_FONT, Tool
from .._kerning_ui import Panel, button, get, helped
from .._records import layer_content

APP = "Layer Manager"
STALE = "The layers changed since the list was made; check the list again."


def user_text(error: Any) -> str:
    """Replace implementation terms before an error reaches the window."""
    return (
        str(error)
        .replace("Native changes may remain", "Some changes may remain")
        .replace("FontLab's native Paste", "FontLab Paste")
        .replace(
            "Native clone changed contour topology",
            "FontLab changed the contour topology while copying",
        )
        .replace(", planned ", ", preview showed ")
        .replace(
            "Make some with Duplicate Current Layer",
            "Make one with Backups > Back up",
        )
    )


def backends() -> Any:
    """The reused App backends (tests replace this)."""
    return layer_manager_backends()


class Modules:
    """A module name the verbatim originals read; resolves to one reused backend."""

    def __init__(self, attribute: str) -> None:
        self.attribute = attribute

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        return getattr(getattr(backends(), self.attribute), name)


class Qt:
    """``fly.qt`` as the originals read it: ``qt.QtGui`` and ``qt.QtCore``."""

    QtCore, QtGui = QtCore, QtGui


def ident(item: Any) -> int | None:
    """``int(item.id)`` of a native object, or None for a missing one.

    Stale keys use the native id, never Python ``id()``: PythonQt may hand
    back a new wrapper for the same layer or glyph on each read.
    """
    return None if item is None else int(item.id)


def subject(names: Iterable[str]) -> str:
    """Undo-label subject: the glyph name, or ``"N glyphs"`` for several."""
    unique = list(dict.fromkeys(str(n) for n in names))
    return unique[0] if len(unique) == 1 else f"{len(unique)} glyphs"


def label(action: str, names: Iterable[str]) -> str:
    """``"Layer Manager: <action> <glyph or N glyphs>"``."""
    return f"{APP}: {action} {subject(names)}"


def commit(
    tool: Tool,
    title: str,
    layers: Sequence[Any],
    glyphs: Sequence[Any],
    mutate: Callable[[], Any],
    *,
    read_back: Callable[[], Iterable[str]] | None = None,
    retain: Sequence[Any] = (),
    allow_bases: bool = False,
    window: int | None = None,
) -> Any:
    """ONE named Undo step through ``tool.shell.history``; None when refused.

    ``layers=[]`` is the originals' layer-creating write (new layers are
    returned by ``mutate``). ``window`` is passed only when given (the
    Copy Layers From Font selection-window and no-editors guards).
    """
    extra: dict[str, Any] = {} if window is None else {"window": window}
    if allow_bases:
        extra["allow_bases"] = True
    return tool.shell.history(title, list(glyphs), mutate, layers=list(layers), read_back=read_back,
                              retain=list(retain), **extra)  # fmt: skip


def refusal_text(tool: Tool) -> str:
    """The shell status text after a refused write; PythonQt exposes ``text`` as a property."""
    return str(get(tool.shell.status.text)) or "The write was refused."


class _CopyState(NamedTuple):
    """Freeze the affected content and the inputs to the linked metrics warning."""

    source_id: int
    target_id: int | None
    source_content: tuple
    target_content: tuple | None
    effective_links: tuple[str, ...]
    bounds: tuple
    warn: bool


def _x_bounds(layer: Any) -> tuple | None:
    box = getattr(layer, "boundingBox", None)
    return None if box is None else (box.x(), box.width())


def _copy_state(
    source: Any,
    target: Any,
    *,
    metrics: bool = True,
    contours: bool = True,
    components: bool = True,
    anchors: bool = True,
) -> _CopyState:
    bounds = ()
    warn = False
    effective = links.formulas(source if metrics else target, keep_slots=True)
    if effective and (contours or components):
        bounds = (_x_bounds(source), _x_bounds(target))
        if contours != components:
            # Equal whole-layer boxes cannot predict the bounds of a mixed copy.
            warn = any(
                bool(shape.isComponent) == components
                for layer in (source, target)
                for shape in layer.shapes
            )
        elif None in bounds:
            warn = bool(source.shapes or getattr(target, "shapes", ()))
        else:
            warn = bounds[0] != bounds[1]
    options = dict(contours=contours, components=components, anchors=anchors, metrics=metrics)
    return _CopyState(
        ident(source), ident(target), layer_content(source, **options),
        layer_content(target, **options) if target is not None else None,
        effective, bounds, warn,
    )


def apply_editor(
    tool: Tool,
    title: str,
    work: list[Any],
    editor: Any,
    *,
    allow_bases: bool = False,
    verify: Callable[[], list[str]] | None = None,
) -> Any:
    """``masters.layers.writer.apply_work`` through ``tool.shell.history``; None when refused.

    ``prepare`` before history, ``write`` and ``settle`` per layer inside it,
    the removed native objects retained, ``check`` as read-back; a read-back
    gap raises the shared ``history.unstored_error`` as the original did.
    """
    layers = [layer for _, layer, _ in work]
    if not layers:
        return {
            "pending_updates": (),
            "pending_note": "",
            "edits": 0,
            "layers": 0,
            "linked": {},
        }
    found = backends()
    glyphs = list({glyph.name: glyph for glyph, _, _ in work}.values())
    prepared = [(layer, editor.prepare(layer, edits)) for _, layer, edits in work]
    retain = [item for _, steps in prepared for item in editor.retain(steps)]

    editor.readback_tolerance = 0.0
    mutate, check = found.layers.write_checks(editor, prepared)

    def read_back() -> list[str]:
        return check() + (verify() if verify else [])

    done = commit(tool, title, layers, glyphs, mutate, read_back=read_back, retain=retain,
                  allow_bases=allow_bases)  # fmt: skip
    if done is None:
        return None
    if done.mismatches:
        raise _history().unstored_error(done.mismatches)
    return result_dict(
        done,
        edits=sum(len(edits) for _, _, edits in work),
        layers=len(work),
        linked=links.for_work(work),
    )


def _history() -> Any:
    import fontlabapp.core.history.glyphs as history  # noqa: PLR0402 - the package __getattr__ is native

    return history


def result_dict(done: Any, **values: Any) -> dict[str, Any]:
    """The originals' result dict around a ``Committed``."""
    return {"pending_note": done.pending_note, "pending_updates": getattr(done, "pending_updates", ()),
            "mismatches": list(done.mismatches), **values}  # fmt: skip


def append_note(text: str, result: dict[str, Any]) -> str:
    """``edit_guards.append_note``: the result text and its pending note."""
    return backends().guards.append_note(text, result)


def font_selection(package: Any, deadline: float) -> list[str]:
    """Use the FontGate carrier guard only when the host exposes that ID."""
    scripting = backends().scripting
    try:
        carrier = scripting.font_id(package)
    except AttributeError:
        carrier = None
    names = scripting.names_font_window_selection(
        expected_fg_id=carrier, deadline=deadline
    )
    if ident(scripting.current_package()) != ident(package):
        raise ValueError("The font changed while reading the selection.")
    return names


def displayed_selection(package: Any) -> tuple[list[str], str]:
    """Only displayed occurrences are sources, even if a skipped slot has a name."""
    selection = backends().selection
    deadline = monotonic() + 2.0
    context = selection.document_context(deadline)
    if context[0] != package.id:
        raise ValueError("The font changed while reading the selection.")
    if context[2] == "font":
        names = font_selection(package, deadline)
        if selection.document_context(deadline) != context:
            raise ValueError(
                "The font window or master changed while reading the selection."
            )
        return list(dict.fromkeys(names)), ""
    capture = selection.capture(deadline, names_only=True)
    if capture.context != context:
        raise ValueError("The font changed while reading the selection.")
    names = list(dict.fromkeys(row.glyph_name for row in capture.occurrences))
    if not capture.skipped:
        return names, ""
    skipped = ", ".join(dict.fromkeys(capture.skipped))
    return names, f"Skipped {skipped} because no layer is displayed."


def require_visible(grid: Any) -> None:
    if grid.proxy.rowCount() != len(grid.rows):
        raise ValueError(
            "Clear the filter and review all rows before applying changes."
        )


class _StatusText(QtGui.QLabel):
    """A hidden status label; ``on_text`` passes each new text to the action bar."""

    on_text: Any = None

    def setText(self, text: str) -> None:  # noqa: N802 - Qt name
        QtGui.QLabel.setText(self, text)  # PythonQt: super() lacks the Qt slots
        if self.on_text is not None:
            self.on_text(text)


def bar_text(panel: Panel) -> Any:
    """The result line of ``panel``: a hidden label whose text the action bar shows."""
    status = _StatusText(panel.widget)
    status.hide()

    said = [""]

    def show(*args: Any) -> None:
        said[0] = str(get(status.text))
        if said[0] and panel.active():
            panel.tool.say(said[0])

    def changed(text: str) -> None:
        # The same result again must not replace a refusal that the bar shows.
        if str(text) != said[0]:
            show()

    status.on_text = changed
    shell = panel.tool.shell
    shell.connect(shell.tabs.currentChanged, show)
    panel.show_status = show
    # Pressed comes before clicked: a new result shows even when its text is the same.
    panel.expect_status = lambda *args: said.__setitem__(0, "")
    shell.connect(shell.refresh_button.pressed, panel.expect_status)
    return status


def bar_actions(panel: Panel, *buttons: Any) -> None:
    """Put the buttons of ``panel`` in the action bar; the last one is the main action."""
    shell = panel.tool.shell
    shell.set_actions(panel.widget, more=list(buttons), primary=buttons[-1])
    for button in buttons[:-1]:  # not for Apply: its refusal must stay
        shell.connect(button.pressed, panel.expect_status)


def hline(layout: Any) -> Any:
    line = QtGui.QHBoxLayout()
    layout.addLayout(line)
    return line


class PlanTab(Panel):
    """One original panel as a tab: controls, dry-run table, Use selection and the verb button.

    Subclasses set ``ACTION`` (the original button), ``HEADERS`` and the
    bound-font refusals ``NO_FONT_TEXT``/``CHANGED_TEXT``; they implement
    ``build_controls(form)``, ``plan()`` (from ``self.bound()`` and
    ``self.names``), ``rows(items)`` (``GlyphRow`` tuples), ``summary(items)``,
    ``key(items)`` (what Apply compares) and ``write(items)`` (a result
    text, or None when the shell refused).
    """

    ACTION = "Apply"
    HEADERS: tuple[str, ...] = ("Glyph",)
    DISARM_ON_STALE = False
    RESELECT = "Use selection"
    RESELECT_HELP = (
        "Reads the glyphs selected in the Font window and rebuilds this list. "
        "The font stays unchanged."
    )
    APPLY_HELP = (
        "Writes the listed layer changes to the selected glyphs as one Undo step. "
        "Rows marked as kept are left unchanged."
    )
    NO_FONT_TEXT = "Open a font and select glyphs. Then run this script again."
    CHANGED_TEXT = "The font changed. Run this script again."
    #: Plan refusals the original showed in the status line (the rest go to the subtitle).
    STATUS_REFUSALS: tuple[str, ...] = ()

    def __init__(self, tool: Tool) -> None:
        super().__init__(tool)
        self.ready = False
        self.package_id: int | None = None
        self.names: list[str] = []
        self.items: list[Any] = []
        self.shown: Any = None
        # What the tab works on is at the left: the selected glyphs, then masters.
        self.page.inputs.addWidget(self.subtitle)
        self.form = QtGui.QVBoxLayout()
        self.layout.addLayout(self.form)
        self.build_controls(self.form)
        self.grid = self.table(list(self.HEADERS), self.row_chosen)
        self.status = bar_text(self)
        self.build_buttons(hline(self.page.inputs))
        self.page.inputs.addStretch(1)
        bar_actions(self, self.apply_button)
        self.ready = True

    # hooks -------------------------------------------------------------------
    def build_controls(self, form: Any) -> None:
        pass

    def build_buttons(self, line: Any) -> None:
        if self.RESELECT:
            self.reselect_button = button(
                self.widget,
                line,
                self.RESELECT,
                self.contain(self.reselect),
                self.RESELECT_HELP,
            )
        line.addStretch()
        self.apply_button = QtGui.QPushButton(self.ACTION, self.widget)
        self.apply_button.setAccessibleName(self.ACTION)
        self.apply_button.clicked.connect(lambda *args: self.press())
        helped(self.apply_button, self.ACTION, self.APPLY_HELP)

    def plan(self) -> Any:
        return []

    def rows(self, items: list[Any]) -> list[tuple]:
        return []

    def summary(self, items: list[Any]) -> str:
        return ""

    def key(self, items: list[Any]) -> Any:
        return tuple(self.rows(items))

    def ready_items(self, items: list[Any]) -> bool:
        return bool(items)

    def write(self, items: list[Any]) -> str | None:
        return None

    def selection(self) -> list[str]:
        """The Font-window selection the original reads (``names_selected_names``)."""
        return self.tool.selected_names()

    def subtitle_text(self) -> str:
        shown = ", ".join(self.names[:8]) + (" …" if len(self.names) > 8 else "")
        count = len(self.names)
        return f"{count} glyph{'' if count == 1 else 's'}: {shown}"

    # binding -----------------------------------------------------------------
    def bind(self) -> None:
        """Use selection stays with the first font even after a failed read."""
        package = self.tool.shell.package()
        if package is None:
            raise ValueError(self.NO_FONT_TEXT)
        if self.package_id is not None and package.id != self.package_id:
            raise ValueError(self.CHANGED_TEXT)
        self.package_id = package.id
        self.names = list(self.selection())

    def bound(self) -> Any:
        """The bound font; refuse a closed or switched font (the original's texts)."""
        if self.package_id is None:
            raise ValueError(self.NO_FONT_TEXT)
        package = self.tool.shell.package()
        if package is None or package.id != self.package_id:
            raise ValueError(self.CHANGED_TEXT)
        return package

    def refresh(self) -> None:
        if (
            self.package_id is None
            or self.tool.package is None
            or self.tool.package.id != self.package_id
        ):
            self.reselect()
        else:
            self.redraw()

    def reselect(self) -> None:
        """Read the selection again and clear the plan on failure."""
        try:
            self.bind()
        except ERRORS as error:
            self.names = []
            self.clear()
            self.subtitle.setText(user_text(error))
            self.status.setText("")
            return
        self.redraw()

    def clear(self) -> None:
        self.items, self.shown = [], None
        self.grid.set_rows([])
        self.apply_button.setEnabled(False)

    def redraw(self) -> None:
        """Plan from the bound font; a refusal clears the list and disables the verb button."""
        if not self.ready:
            return
        try:
            items = self.plan()
        except ERRORS as error:
            self.clear()
            if str(error) in self.STATUS_REFUSALS:
                self.status.setText(user_text(error))
            else:
                self.subtitle.setText(
                    NO_FONT
                    if self.tool.package is None and not str(error)
                    else user_text(error)
                )
                self.status.setText("")
            return
        self.items, self.shown = items, self.key(items)
        self.subtitle.setText(self.subtitle_text())
        self.grid.set_rows(self.rows(items))
        self.apply_button.setEnabled(self.ready_items(items))
        self.status.setText(self.summary(items))

    def press(self) -> None:
        self.run(self.apply)

    def checked(self) -> list[Any]:
        """Plan again; refuse a plan that is not the list on screen."""
        items = self.plan()
        if self.shown is None or self.key(items) != self.shown:
            self.redraw()
            if self.DISARM_ON_STALE:
                self.shown = None
                self.apply_button.setEnabled(False)
            raise ValueError(STALE)
        return items

    def apply(self) -> None:
        require_visible(self.grid)
        items = self.checked()
        text = self.write(items)
        self.redraw()
        if text is not None:
            self.note(text)

    def note(self, text: str) -> None:
        self.status.setText(text)
        self.tool.say(text)

    def run(self, action: Callable[[], Any]) -> Any:
        """A refusal goes to the tab status and the shell status line."""
        try:
            return action()
        except ERRORS as error:
            self.status.setText(user_text(error))
            self.tool.say(f"{self.tool.app}: {user_text(error)}")
            return None

    def row_chosen(self, name: str, layer: Any) -> None:
        if self.tool.preview is not None and name:
            self.tool.preview.load(name, layer or None)


class FactPlanTab(PlanTab):
    """Reuse whole-font facts only between control edits of the same preview."""

    facts: Any = None

    def refresh(self) -> None:
        self.facts = None
        super().refresh()

    def reselect(self) -> None:
        self.facts = None
        super().reselect()

    def checked(self) -> list[Any]:
        self.facts = None
        return super().checked()


__all__ = [
    "APP", "STALE", "FactPlanTab", "Modules", "PlanTab", "Qt", "append_note", "apply_editor", "backends", "commit", "hline",
    "ident", "label", "result_dict", "subject", "user_text",
]  # fmt: skip
