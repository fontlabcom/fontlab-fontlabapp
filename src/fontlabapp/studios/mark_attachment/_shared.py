# this_file: src/fontlabapp/studios/mark_attachment/_shared.py
# SPDX-License-Identifier: Apache-2.0
"""Mark Attachment shared pieces: reused backends, the dry run, one labelled Apply and the planned-layer tab base.

The originals' plans (``components.writer`` / ``anchors.writer`` ``collect``
over explicit layers) are kept. Their apply step is replaced by
``AppShell.history`` over exactly the planned layers: ``prepare`` before
history, ``write`` inside it and the original read-back after it, one
``Mark Attachment: <action> <subject>`` Undo step. Auto layers are skipped,
and, as in the originals, a glyph that owns auto layers or is a base of
one is refused outright (``blocked_rows`` and ``require_safe``).
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from PythonQt import QtGui

from fontlabapp.core import linked_metrics as links
from fontlabapp.core.scripting import mark_attachment_backends
from fontlabapp.qt.help import set_help

from .._kerning import NO_FONT, Tool
from .._kerning_ui import Panel, button, get
from .._tool_page import SelectionInput, TabText

APP = "Mark Attachment"
STALE = "The glyphs changed since the preview. Press Refresh."
ROUNDING_NOTE = "Check Preferences > Rounding."
SHOWN_NAMES = 8
COLUMNS = ["Glyph", "Master", "Item", "Current", "New"]


def backends() -> Any:
    """``core.scripting.mark_attachment_backends()`` (tests replace it)."""
    return mark_attachment_backends()


class Modules:
    """A module name the verbatim originals read; resolves to one reused backend."""

    def __init__(self, attribute: str) -> None:
        self.attribute = attribute

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        return getattr(getattr(backends(), self.attribute), name)


def subject(names: Iterable[str]) -> str:
    """Undo-label subject: the glyph name, or ``"N glyphs"`` for several."""
    unique = list(dict.fromkeys(names))
    return unique[0] if len(unique) == 1 else f"{len(unique)} glyphs"


def label(action: str, names: Iterable[str]) -> str:
    """``Mark Attachment: <action> <subject>``."""
    return f"{APP}: {action} {subject(names)}"


def plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def find_glyphs(package: Any, names: Iterable[str]) -> list[Any]:
    """The existing glyphs of ``names`` in ``package``, in order."""
    found = (package.findName(name) for name in names)
    return [glyph for glyph in found if glyph is not None and not glyph.isNull]


@dataclass
class Dry:
    """One dry run: exactly the ``work`` Apply writes, the shown rows and why Apply is off."""

    work: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    skipped: list = field(default_factory=list)
    problem: str = ""
    shown: tuple = ()

    @property
    def edits(self) -> int:
        return sum(len(edits) for _, _, edits in self.work)


def dry_run(
    writer: Any,
    package: Any,
    glyphs: list[Any],
    masters: list[str],
    planner: Callable[..., Any],
) -> Dry:
    """Plan once with ``writer.collect`` (the original's plan) and decide whether Apply may run."""
    history = backends().history
    plan = writer.collect(glyphs, masters, planner)
    facts = history.scan_auto_facts(package)
    problem = plan.problems[0] if plan.problems else ""
    if plan.work:  # the originals' refresh: blocked rows first, then require_safe
        plan.rows[:0] = writer.blocked_rows(plan.work, facts)
        if not problem:
            try:
                writer.require_safe(plan.work, facts)
            except ValueError as error:
                problem = str(error)
    rows = []
    for text, change in plan.rows:
        name, _, master = text.partition(" · ")
        rows.append(
            (
                name,
                master or None,
                (change.name, change.old, change.problem or change.new),
            )
        )
    shown = (
        tuple((g.name, str(layer.name), tuple(edits)) for g, layer, edits in plan.work),
        tuple(map(str, rows)),
    )
    return Dry(
        plan.work,
        rows,
        plan.skipped,
        problem,
        shown,
    )


def apply(
    tool: Tool, action: str, dry: Dry, replan: Callable[[], Dry | None], edit: Any
) -> bool:
    """Write exactly the edits of ``dry`` as one named Undo step through ``tool.shell.history``.

    ``edit`` supplies the original writer's write and read-back steps. A live plan
    that differs from ``dry`` raises ``ValueError(STALE)`` before any write.
    Return True when FontLab committed; a refusal stays in the status line.
    """
    if not dry.work:
        raise ValueError("Nothing to change.")
    if dry.problem:
        raise ValueError(dry.problem)
    live = replan() if tool.package is not None else None
    if live is None or live.shown != dry.shown or live.problem:
        raise ValueError(STALE)
    work = live.work
    title = label(action, (glyph.name for glyph, _, _ in work))
    glyphs = list({glyph.name: glyph for glyph, _, _ in work}.values())
    layers = [layer for _, layer, _ in work]
    mutate, read_back, linked = edit.write_checks(work)
    committed = tool.shell.history(
        title, glyphs, mutate, layers=layers, read_back=read_back, operation=edit.operation
    )
    if committed is None:
        return False
    if committed.mismatches:
        tool.say(
            "Partly applied: "
            + "; ".join(committed.mismatches)
            + f". {ROUNDING_NOTE}"
        )
        return True
    note = f" · {plural(len(dry.skipped), 'auto layer')} skipped" if dry.skipped else ""
    note += f" · {committed.pending_note}" if committed.pending_note else ""
    if linked:
        note += "\n" + links.result(linked)
    links.tooltip(getattr(tool.shell, "status", None), linked)
    tool.say(
        f"{edit.done} {plural(live.edits, edit.noun)} on {plural(len(work), 'layer')}{note}"
    )
    return True


class MoveEdit:
    """Align By Anchor's component offsets: ``components.writer.MoveEditor`` steps and read-back."""

    done, noun = "Moved", "component"
    operation = "geometry"

    def write_checks(self, work: list) -> tuple[Callable, Callable, dict]:
        writer = backends().components
        editor = writer.MoveEditor()
        prepared = [(layer, editor.prepare(layer, edits)) for _, layer, edits in work]
        return (*writer.write_checks(editor, prepared), links.for_work(work))


class AnchorEdit:
    """Add Anchors' new pins: ``anchors.writer`` prepare/write and ``unstored`` read-back."""

    done, noun = "Added", "anchor"
    operation = "marks"

    def write_checks(self, work: list) -> tuple[Callable, Callable, dict]:
        writer = backends().anchors
        prepared = [(layer, writer.prepare(layer, edits)) for _, layer, edits in work]
        return writer.write_checks(work, prepared)


class PlanPanel(Panel):
    """A planned layer edit: subclasses set ``ACTION``/``UNDO``/``WRITER`` and the hooks."""

    ACTION = "Apply"
    TABLE_HELP = ""
    UNDO = ""
    #: ``backends()`` attribute of the original's writer: "components" or "anchors".
    WRITER = ""

    def __init__(self, tool: Tool) -> None:
        super().__init__(tool)
        self.built = False  # option slots fire while the controls are built
        self.selection = SelectionInput(
            self.widget,
            read=self.contain(self.reload_view),
            on_current=lambda name: self.row_chosen(name, self.tool.current),
        )
        self.page.inputs.addWidget(self.page.embed(self.selection), 2)
        self.page.inputs.addWidget(self.subtitle)
        form = QtGui.QVBoxLayout()
        self.layout.addLayout(form)
        self.form = form
        self.build_controls(form)
        self.grid = self.table(list(COLUMNS), self.row_chosen)
        self.grid.layer_column = True
        set_help(self.grid.view, "Changes", self.TABLE_HELP)
        set_help(
            self.grid.filter_box,
            "Filter",
            "Shows only rows containing the text you type. Clear Filter before Apply.",
        )
        self.grid.connect(self.grid.filter_box.textChanged, lambda *args: self.sync())
        self.count = TabText(tool.shell, self.widget)
        buttons = QtGui.QHBoxLayout()
        self.layout.addLayout(buttons)
        self.footer_twins = [
            button(self.widget, buttons, "Refresh", tool.reload),
            button(self.widget, buttons, self.ACTION, self.apply),
        ]
        self.apply_button = self.footer_twins[1]
        self.dry = Dry()
        self.glyphs: list[Any] = []
        self.source_names: list[str] = []
        self.source_master = ""
        self.source_package_id: Any = None
        self.built = True

    # hooks -------------------------------------------------------------------
    def build_controls(self, form: Any) -> None:  # pragma: no cover - overridden
        pass

    def planner(
        self, glyphs: list[Any], masters: list[str]
    ) -> Callable[..., list[Any]]:  # pragma: no cover
        raise NotImplementedError

    def masters(self) -> list[str]:
        return [self.tool.current] if self.tool.current else []

    def editor(self) -> Any:  # pragma: no cover - overridden
        raise NotImplementedError

    def summary(self) -> str:
        dry = self.dry
        return f"{plural(dry.edits, 'change')} on {plural(len(dry.work), 'layer')}"

    # plan --------------------------------------------------------------------
    def clear(self) -> None:
        self.dry = Dry()
        self.glyphs = []
        self.grid.set_rows([])
        self.count.setText("")
        self.apply_button.setEnabled(False)
        self.update_footer()

    def plan(self) -> Dry | None:
        tool = self.tool
        if tool.package is None:
            self.subtitle.setText(NO_FONT)
            return None
        package = tool.shell.package()
        if package is None or bool(getattr(package, "isNull", False)):
            raise ValueError("The original font is closed; reopen this tool.")
        if self.source_package_id is not None and package.id != self.source_package_id:
            raise ValueError("The original font changed. Press Refresh.")
        if self.source_master and str(package.master) != self.source_master:
            raise ValueError("The active master changed. Press Refresh.")
        if not self.source_master:
            self.source_names = tool.selected_names()
            self.source_master = tool.current
            self.source_package_id = package.id
        glyphs = find_glyphs(tool.package, self.source_names)
        if not glyphs:
            self.subtitle.setText(
                "Select glyphs in the Font window, then press Refresh."
            )
            return None
        masters = self.masters()
        self.glyphs = glyphs
        self.subtitle.setText(self.intro())
        self.subtitle.hide()  # the list at the left says the same
        planner = self.planner(glyphs, masters)
        return dry_run(
            getattr(backends(), self.WRITER), tool.package, glyphs, masters, planner
        )

    def intro(self) -> str:
        count = len(self.glyphs)
        names = ", ".join(g.name for g in self.glyphs[:SHOWN_NAMES]) + (
            " …" if count > SHOWN_NAMES else ""
        )
        return f"{plural(count, 'glyph')}: {names}"

    def refresh(self) -> None:
        if not self.built:
            return
        self.clear()
        try:
            dry = self.plan()
        finally:
            self.selection.set_names(glyph.name for glyph in self.glyphs)
        if dry is None:
            return
        self.dry = dry
        self.grid.set_rows(dry.rows)
        self.sync()

    def reload_view(self) -> None:
        """Only explicit Refresh adopts another selection or active master."""
        self.source_names = []
        self.source_master = ""
        self.source_package_id = None
        super().reload_view()

    def filtered(self) -> bool:
        """Whether the table currently hides any planned rows."""
        return bool(get(self.grid.filter_box.text).strip())

    def ready(self) -> bool:
        return bool(self.dry.work) and not self.dry.problem and not self.filtered()

    def sync(self, *args: Any) -> None:
        """Enable Apply only for a non-empty plan that is not refused; say why in the count line."""
        dry = self.dry
        self.apply_button.setEnabled(self.ready())
        self.update_footer()
        text = self.summary() if dry.work else "Nothing to change"
        if dry.skipped:
            text += f" · {plural(len(dry.skipped), 'auto layer')} skipped"
        if dry.problem:
            text = f"Refused. {dry.problem}"
        if self.filtered() and dry.work:
            text = "Clear Filter before Apply; hidden changes would be written."
        if not dry.problem and self.WRITER == "components" and (
            note := links.preview(backends().components.linked_offsets(dry.work))
        ):
            text += "\n" + note
        self.count.setText(text)

    def row_chosen(self, name: str, master: Any) -> None:
        """Show the row's glyph on its master in the TMetrics preview."""
        preview = self.tool.preview
        if preview is not None and name:
            preview.set_text(f"/{name}")
            if master:
                preview.set_layer(master)

    def apply(self) -> bool:
        """Write the shown plan as one Undo step, then re-read every tab."""
        dry = self.dry

        def write() -> bool:
            if self.filtered():
                raise ValueError("Clear Filter before Apply.")
            done = apply(self.tool, self.UNDO, dry, self.plan, self.editor())
            status = self.tool.status if done else get(self.tool.shell.status.text)
            self.tool.reload()
            self.tool.say(status)
            return done

        return bool(self.run(write))


__all__ = [
    "APP", "COLUMNS", "STALE", "AnchorEdit", "Dry", "Modules", "MoveEdit",
    "PlanPanel", "apply", "backends", "dry_run", "find_glyphs", "label", "plural", "subject",
]  # fmt: skip
