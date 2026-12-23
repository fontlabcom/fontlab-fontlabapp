# this_file: src/fontlabapp/studios/component_studio/_shared.py
# SPDX-License-Identifier: Apache-2.0
"""Component Studio shared pieces: reused backends, the planned-layer tab and one labelled Apply.

The originals' panels (``components.panel`` ``ComponentPanel``) planned with
``components.writer.collect`` over explicit layers and wrote with
``components.writer.apply_work``. Their plans, refusals and texts are kept.
Only the write moves: ``prepare`` before history, ``write`` plus ``settle``
inside ``AppShell.history`` (with the removed components retained, fl#7641),
the original editor's read-back after it, as one
``Component Studio: <action> <subject>`` Undo step over exactly the planned
layers. Apply plans again from live data and refuses when the plan differs
from the one on screen. As in the originals, a glyph that owns auto layers
or is a base of one is refused outright (no opt-in: no original has one).
"""

from collections.abc import Iterable
from functools import cache
from typing import Any

from PythonQt import QtGui

import fontlabapp.core.history.glyphs as history  # noqa: PLR0402 - the package __getattr__ is native
from fontlabapp.core import linked_metrics as links
from fontlabapp.core.scripting import component_studio_backends
from fontlabapp.qt.help import set_help

from .._kerning import NO_FONT, Tool
from .._kerning_ui import SCOPE_HELP, Panel, button, combo, get, row
from .._tool_page import SelectionInput, TabText

APP = "Component Studio"
STALE = "The glyphs changed since the preview. Press Refresh."
MAX_ROWS = 500
SHOWN_NAMES = 8


@cache
def backends() -> Any:
    """Reuse the module references across components. Layer data stays live."""
    return component_studio_backends()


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
    """``Component Studio: <action> <subject>``."""
    return f"{APP}: {action} {subject(names)}"


def plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def find_glyphs(package: Any, names: Iterable[str]) -> list[Any]:
    """The existing glyphs of ``names`` in ``package``, in order (the originals' scan)."""
    found = (package.findName(name) for name in names)
    return [glyph for glyph in found if glyph is not None]


def fingerprint(plan: Any) -> tuple:
    """What the table shows and what Apply writes, comparable between two plans."""
    return backends().components._plan_snapshot(plan)


def _linked_targets(editor: Any, work: list, *, preview: bool = False) -> dict[str, tuple[str, ...]]:
    """Replacing a base can change the ink bounds even at the same offset."""
    from .replace import ReplaceEditor

    writer = backends().components
    if preview and isinstance(editor, writer.MoveEditor):
        return writer.linked_offsets(work)
    if isinstance(editor, (writer.MoveEditor, ReplaceEditor)):
        return links.for_work(work)
    return {}


def write(tool: Tool, title: str, work: list, editor: Any) -> dict | None:
    """Write ``work`` with ``editor`` as ONE ``tool.shell.history`` step titled ``title``.

    The original ``apply_work`` steps: ``prepare`` before history, ``write``
    and ``settle`` per layer inside it, ``retain`` the removed native
    objects, the editor's ``check`` as read-back. None when refused (the
    status line says why); a read-back gap is reported with the shared
    ``unstored_error`` text.
    """
    writer = backends().components
    glyphs = list({glyph.name: glyph for glyph, _, _ in work}.values())
    layers = [layer for _, layer, _ in work]
    prepared = [(layer, editor.prepare(layer, edits)) for _, layer, edits in work]
    retain = [item for _, steps in prepared for item in editor.retain(steps)]

    linked = _linked_targets(editor, work)
    mutate, read_back = writer.write_checks(
        editor,
        prepared,
        linked_geometry=bool(linked),
    )
    committed = tool.shell.history(title, glyphs, mutate, layers=layers, retain=retain,
                                   read_back=read_back)  # fmt: skip
    if committed is None:
        return None
    return {
        "edits": sum(len(edits) for _, _, edits in work),
        "glyphs": len(glyphs),
        "layers": len(work),
        "pending_note": committed.pending_note,
        "mismatches": list(committed.mismatches),
        "linked": linked,
    }


class ComponentPanel(Panel):
    """The originals' component panel as a tab: controls, the dry-run table, Refresh and Apply.

    Subclasses set ``ACTION``/``DONE``/``HEADERS`` (the original's) and
    ``UNDO`` (the Undo label's action) and fill in the hooks.
    """

    fingerprint = staticmethod(fingerprint)
    ACTION = "Apply"
    DONE = "Changed"
    APPLY_HELP: str
    TABLE_HELP: str
    UNDO = ""
    HEADERS: tuple[str, ...] = ("Glyph · master", "Component", "Becomes")
    #: The original's master scope default: 0 current master, 1 all masters.
    SCOPE = 0
    #: The tab works on glyphs and lists them at the left.
    USES_SELECTION = True
    selection: Any = None

    def __init__(self, tool: Tool) -> None:
        super().__init__(tool)
        self.ready = False  # option slots fire while the controls are built
        self.scope: Any = None
        self.scoped = False
        self.package: Any = None
        self.package_id: Any = None
        self.current_master = ""
        self.glyphs: list[Any] = []
        self.facts = history.auto_facts(())
        if self.USES_SELECTION:
            self.selection = SelectionInput(
                self.widget,
                read=self.contain(self.refresh),
                on_current=self.show_name,
            )
            self.page.inputs.addWidget(self.page.embed(self.selection), 2)
            self.page.inputs.addWidget(self.subtitle)
        form = QtGui.QVBoxLayout()
        self.layout.addLayout(form)
        self.form = form
        self.build_controls(form)
        columns = ["Glyph", "Master", *self.HEADERS[1:]]
        self.grid = self.table(columns, self.row_chosen)
        self.grid.layer_column = True
        set_help(
            self.grid.filter_box,
            "Filter",
            "Find rows by glyph, master or value. Clear the filter before applying changes.",
        )
        set_help(
            self.grid.view,
            "Component changes",
            self.TABLE_HELP + " Choose a row to preview its glyph and master. "
            f"The table shows the first {MAX_ROWS} rows. Apply changes all eligible rows.",
        )
        self.count = TabText(self.tool.shell, self.widget)
        self.apply_button = button(
            self.widget, self.layout, self.ACTION, self.apply, self.APPLY_HELP
        )
        self.footer_twins = [self.apply_button]
        self.apply_button.setEnabled(False)
        self.grid.filter_box.textChanged.connect(self.contain(self.filter_changed))
        self.plan = backends().components.Plan()
        self.problem = ""
        self.shown: tuple = ((), ())
        self.last_result: dict = {}
        self.ready = True

    # controls ----------------------------------------------------------------
    def show_name(self, name: str) -> None:
        """A click in the glyph list: show that glyph on the font's master."""
        if self.tool.preview is not None:
            self.tool.preview.load(name, self.current_master or None)

    def scope_box(
        self, layout: Any, *, plain: bool = False, title: str = "Masters"
    ) -> Any:
        """The originals' Masters combo: "Current master (M)" / "All masters (N)"."""
        box = combo(self.widget, [], self.contain(self.replan))
        row(self.widget, layout, title, box, SCOPE_HELP)
        self.scope = box
        return box

    def relabel(self) -> None:
        """Keep the scope combo in step with the font; the first fill takes the original's default."""
        box = self.scope
        if box is None:
            return
        index = get(box.currentIndex) if self.scoped else self.SCOPE
        box.blockSignals(True)
        box.clear()
        box.addItem(f"Current master ({self.tool.current})")
        box.addItem(f"All masters ({len(self.tool.masters)})")
        box.setCurrentIndex(max(index, 0))
        box.blockSignals(False)
        self.scoped = True

    def chosen_masters(self) -> list[str]:
        """Masters in scope: the scope combo picks the current master or all."""
        if self.scope is not None and get(self.scope.currentIndex) == 0:
            return [self.current_master] if self.current_master else []
        return list(self.tool.masters)

    # hooks -------------------------------------------------------------------
    def build_controls(self, form: Any) -> None:  # pragma: no cover - overridden
        pass

    def can_apply(self) -> bool:
        return bool(get(self.apply_button.isEnabled))

    @staticmethod
    def preview_note(total: int, edits: int) -> str:
        """The preview is limited, but the live plan includes every eligible row."""
        if total <= MAX_ROWS:
            return ""
        if not edits:
            return f"\nShowing {MAX_ROWS} of {total}."
        scope = "all of them" if total == edits else f"{edits} eligible rows"
        return f"\nShowing {MAX_ROWS} of {total}; Apply changes {scope}."

    def preview_problem(self) -> str:
        if str(get(self.grid.filter_box.text)).strip():
            return "Clear the table filter before applying changes."
        return ""

    def filter_changed(self, *args: Any) -> None:
        if not self.ready:
            return
        problem = self.preview_problem() if self.plan.work else ""
        self.apply_button.setEnabled(bool(self.plan.work) and not self.problem and not problem)
        if self.glyphs:
            self.count.setText(self.status_text(self.plan, problem))

    def glyph_names(self) -> list[str]:
        """Glyphs the tab works on: the Font window selection."""
        return self.tool.selected_names()

    def on_reload(self) -> None:
        """Refresh control contents that depend on the font."""

    def planner(self) -> Any:  # pragma: no cover - overridden
        raise NotImplementedError

    def editor(self) -> Any:  # pragma: no cover - overridden
        raise NotImplementedError

    def make_plan(self, package: Any, glyphs: list[Any], facts: Any) -> tuple[Any, str]:
        """The original panel's plan: ``collect``, blocked rows first, then ``require_safe``."""
        writer = backends().components
        plan, problem = writer.Plan(), ""
        try:
            plan = writer.collect(glyphs, self.chosen_masters(), self.planner())
        except ValueError as error:
            problem = str(error)
        if plan.problems:
            problem = plan.problems[0]
        if plan.work:
            plan.rows[:0] = writer.blocked_rows(plan.work, facts)
            if not problem:
                try:
                    writer.require_safe(plan.work, facts)
                except ValueError as error:
                    problem = str(error)
        return plan, problem

    def final_plan(self, package: Any, glyphs: list[Any], facts: Any, plan: Any) -> Any:
        """The plan Apply writes; the live plan by default."""
        return plan

    def summary(self, plan: Any) -> str:
        """Status line when Apply is possible, or when nothing is to do."""
        if not plan.rows:
            return "No components to change on the selected glyphs"
        return f"{plural(plan.edits, 'component change')} on {plural(len(plan.work), 'layer')}"

    def done_text(self, result: dict, plan: Any) -> str:
        """Report edits across masters once per affected glyph."""
        skipped = len(plan.skipped)
        note = f" · {plural(skipped, 'auto layer')} skipped" if skipped else ""
        queued = result.get("pending_note", "")
        note += f" · {queued}" if queued else ""
        changes = f"{self.DONE} {plural(result['edits'], 'component')}"
        if self.tool.app != APP:  # Component Audit keeps its layer summary.
            return f"{self.title(plan)}. {changes} on {plural(result['layers'], 'layer')}{note}"
        return f"{changes} in {plural(result['glyphs'], 'glyph')}.{note}"

    def title(self, plan: Any) -> str:
        return label(self.UNDO, (glyph.name for glyph, _, _ in plan.work))

    # read --------------------------------------------------------------------
    def intro(self) -> str:
        """Subtitle text. Names the glyphs, or says what is missing."""
        if self.package is None:
            return NO_FONT
        if not self.glyphs:
            return "Select glyphs in the Font window, then press Refresh."
        count = len(self.glyphs)
        names = ", ".join(g.name for g in self.glyphs[:SHOWN_NAMES]) + (
            " …" if count > SHOWN_NAMES else ""
        )
        return f"{count} glyph{'s' if count != 1 else ''}: {names}"

    def clear(self) -> None:
        self.plan = backends().components.Plan()
        self.problem = ""
        self.shown = ((), ())
        self.grid.set_rows([])
        self.count.setText("")
        self.apply_button.setEnabled(False)

    def refresh(self) -> None:
        """Refresh: read font, selection and the auto-composite map again, then plan."""
        if not self.ready:
            return
        self.clear()
        tool = self.tool
        self.package = tool.package
        self.package_id = self.package.id if self.package is not None else None
        self.current_master = tool.current
        self.relabel()
        self.glyphs, self.facts = [], history.auto_facts(())
        if self.package is not None:
            self.glyphs = find_glyphs(self.package, self.glyph_names())
            self.facts = history.scan_auto_facts(self.package)
        if self.selection is not None:
            self.selection.set_names(glyph.name for glyph in self.glyphs)
        self.on_reload()
        self.replan()

    def replan(self) -> None:
        """Recompute the plan from the controls; fill the table; enable Apply only when it is safe."""
        if not self.ready:
            return
        self.subtitle.setText(self.intro())
        if self.selection is not None and self.glyphs:
            self.subtitle.hide()  # the list at the left says the same
        plan, problem = backends().components.Plan(), ""
        if self.package is not None and self.glyphs:
            plan, problem = self.make_plan(self.package, self.glyphs, self.facts)
        self.plan, self.problem, self.shown = plan, problem, self.fingerprint(plan)
        self.fill(plan)
        preview_problem = self.preview_problem() if plan.work else ""
        self.apply_button.setEnabled(
            bool(plan.work) and not problem and not preview_problem
        )
        self.count.setText(self.status_text(plan, preview_problem) if self.glyphs else "")

    def status_text(self, plan: Any, preview_problem: str = "") -> str:
        if self.problem:
            return preview_problem or self.problem
        text = preview_problem or self.summary(plan)
        if plan.work and not preview_problem:
            text += self.preview_note(len(plan.rows), plan.edits)
        if plan.work and (
            note := links.preview(_linked_targets(self.editor(), plan.work, preview=True))
        ):
            text += "\n" + note
        return text

    def cells(self, change: Any) -> tuple[str, ...]:
        """Row texts after glyph and master: 3 original columns (component, result) or 4 (with current)."""
        last = change.problem or change.new
        if len(self.HEADERS) == 3:
            return (change.name, last)
        return (change.name, change.old, last)

    def fill(self, plan: Any) -> None:
        rows = []
        for text, change in plan.rows[:MAX_ROWS]:
            name, _, master = text.partition(" · ")
            rows.append((name, master or None, self.cells(change)))
        self.grid.set_rows(rows)

    def row_chosen(self, name: str, master: Any) -> None:
        """Load the row's glyph on its master in the TGlyph preview."""
        if self.tool.preview is not None and name:
            self.tool.preview.load(name, master or None)

    # write -------------------------------------------------------------------
    def require_masters(self, package: Any) -> None:
        """Check All masters against the live font before replanning."""
        if (
            self.scope is not None
            and get(self.scope.currentIndex) == 1
            and list(map(str, package.masters)) != self.tool.masters
        ):
            raise ValueError("The masters changed. Press Refresh.")

    def live_glyphs(self) -> tuple[Any, list[Any]]:
        """Re-resolve the bound font and the scanned glyphs. ValueError when stale (the originals' texts)."""
        package = self.tool.shell.package()
        if package is None or package.id != self.package_id:
            raise ValueError("The font changed. Press Refresh.")
        if str(package.master) != self.current_master:
            raise ValueError("The master changed. Press Refresh.")
        self.require_masters(package)
        glyphs = [package.findName(glyph.name) for glyph in self.glyphs]
        if any(glyph is None or glyph.isNull for glyph in glyphs):
            raise ValueError("The glyphs changed. Press Refresh.")
        return package, glyphs

    def live_plan(self) -> tuple[Any, Any, Any]:
        """Plan again from live data; refuse a refused, empty or changed plan before any write."""
        package, glyphs = self.live_glyphs()
        facts = history.scan_auto_facts(package)
        plan, problem = self.make_plan(package, glyphs, facts)
        if problem:
            raise ValueError(problem)
        if preview_problem := self.preview_problem():
            raise ValueError(preview_problem)
        if self.fingerprint(plan) != self.shown:
            raise ValueError(STALE)
        if not plan.work:
            raise ValueError("Nothing to change.")
        return package, facts, self.final_plan(package, glyphs, facts, plan)

    def apply(self) -> bool:
        """Write the shown plan as one Undo step, then re-read every tab."""

        def run() -> bool:
            _, _, plan = self.live_plan()
            title = self.title(plan)
            result = write(self.tool, title, plan.work, self.editor())
            if result is None:
                status = get(self.tool.shell.status.text)
                self.tool.reload()
                self.tool.say(status)
                return False
            self.last_result = result
            if result["mismatches"]:
                text = f"{title}. {history.unstored_error(result['mismatches'])}"
            else:
                text = self.done_text(result, plan)
                if note := links.result(result["linked"]):
                    text += "\n" + note
            self.after_apply()
            self.tool.say(text)
            links.tooltip(
                self.tool.shell.status, () if result["mismatches"] else result["linked"]
            )
            return True

        return bool(self.run(run))

    def after_apply(self) -> None:
        """Show the new state of the font."""
        self.tool.reload()


__all__ = [
    "APP", "MAX_ROWS", "STALE", "ComponentPanel", "Modules", "backends", "find_glyphs",
    "fingerprint", "label", "plural", "subject", "write",
]  # fmt: skip
