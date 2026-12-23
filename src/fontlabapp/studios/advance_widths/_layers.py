# this_file: src/fontlabapp/studios/advance_widths/_layers.py
# SPDX-License-Identifier: Apache-2.0
"""The dry-run-then-Apply tab of Advance Widths (Round & scale, Tabular, Marks).

What: ``LayerPanel`` shows the master scope of the originals' metrics
panels, the tab's own controls and a ``GlyphTable`` of exactly the layers
Apply changes (real glyph and master per row, skip notes kept). Refresh
re-reads the selection, plans once and stores that snapshot; Apply writes
exactly the shown pending layers through ``widths.apply`` (refused as stale
when a layer changed in between). The "Edit bases of auto glyphs anyway"
tick is off by default, shown only with a rebuild note, and resets whenever
the planned glyph set changes. Used by the Advance Widths tab modules.
"""

from typing import Any

from PythonQt import QtCore, QtGui

from .._kerning import Tool
from .._kerning_ui import BarText, Panel, button, check, get
from . import widths

SHOWN_NAMES = widths.metrics_panel.MAX_NAMES


def check_source(tool: Tool) -> None:
    """Verify the bound font and the master scope last read by Refresh."""
    package = tool.shell.package()
    if package is not None and (
        list(package.masters) != tool.masters or package.master != tool.current
    ):
        raise ValueError("Masters changed. Press Refresh.")


def show_glyph(tool: Tool, name: str, master: Any) -> None:
    """Preview ``name`` on ``master`` in the read-only TMetrics."""
    if tool.preview is None or not name:
        return
    tool.preview.set_text(f"/{name}")
    if master:
        tool.preview.set_layer(master)


class LayerPanel(Panel):
    """A planned layer edit; subclasses set ``MODES`` and fill in the hooks."""

    ACTION = "Apply"
    #: (mode key, Undo action, column headers after "Glyph" and "Master").
    MODES: tuple[tuple[str, str, tuple[str, ...]], ...] = ()

    def __init__(self, tool: Tool) -> None:
        super().__init__(tool)
        form = QtGui.QVBoxLayout()
        self.layout.addLayout(form)
        #: The left area: which masters and, in most tabs, which glyphs.
        self.targets = self.page.inputs
        # ``subtitle`` names the glyphs, so it belongs beside them.
        self.targets.addWidget(self.subtitle)
        self.scope = self.scope_box(self.targets, plain=True)
        self._timer = QtCore.QTimer(self.widget)
        self._timer.setSingleShot(True)
        tool.shell.connect(self._timer.timeout, self.step_view)
        #: Answers about locked components; reading them exports the glyph.
        self._component_notes: dict = {}
        self._stepping = False
        self.build_controls(form)
        self.targets.addStretch(1)
        self.grids = {
            key: self.table(["Glyph", "Master", *headers, "Note"], self.row_chosen)
            for key, _, headers in self.MODES
        }
        for grid in self.grids.values():
            grid.connect(grid.filter_box.textChanged, lambda *args: self.sync())
        self.count = BarText(self)
        self.allow = check(
            self.widget,
            self.layout,
            widths.metrics_panel.ALLOW_AUTO_LABEL,
            False,
            self.sync,
            "Allows changes to glyphs that other glyphs are built from automatically, "
            "for example A in Aacute. FontLab then rebuilds those glyphs too.",
        )
        buttons = QtGui.QHBoxLayout()
        self.layout.addLayout(buttons)
        #: Hidden in the studio window, whose footer has the same two buttons.
        self.footer_twins = [
            button(self.widget, buttons, "Refresh", tool.reload),
            button(self.widget, buttons, self.ACTION, self.apply),
        ]
        self.apply_button = self.footer_twins[1]
        self.entries: list[Any] = []
        self.work: list[Any] = []
        self.shown: tuple = ()
        self.note = ""
        self.dependants: list[str] = []
        self.override_for: frozenset[str] = frozenset()
        self.show_mode()

    # hooks -------------------------------------------------------------------
    def build_controls(self, form: Any) -> None:  # pragma: no cover - overridden
        pass

    def mode(self) -> str:
        return self.MODES[0][0]

    def planner(
        self, glyphs: list[Any], masters: list[str]
    ) -> Any:  # pragma: no cover - overridden
        raise NotImplementedError

    def hint(self) -> str:  # pragma: no cover - overridden
        raise NotImplementedError

    def target_glyphs(self) -> list[Any]:
        """The Font window selection (the originals' default glyph source)."""
        return widths.find_glyphs(self.tool.package, self.tool.selected_names())

    def empty_message(self) -> str:
        return "Select glyphs in the Font window, then press Refresh."

    # state -------------------------------------------------------------------
    def undo_action(self) -> str:
        return next(action for key, action, _ in self.MODES if key == self.mode())

    def show_mode(self) -> None:
        for key, grid in self.grids.items():
            grid.widget.setVisible(key == self.mode())

    def schedule_refresh(self) -> None:
        """Keep the old table visible during a burst, but invalidate its write plan."""
        self.work, self.shown = [], ()
        self._timer.start(200)
        self.count.setText("Updating preview…")
        self.apply_button.setEnabled(self.ready())

    def step_view(self) -> None:
        """Preview new values. The font did not change, so keep the answers about components."""
        self._stepping = True
        try:
            self.reload_view()
        finally:
            self._stepping = False

    def own_text(self) -> str:
        return self.count.text()

    def clear(self) -> None:
        self._timer.stop()
        self.entries, self.work, self.shown, self.note = [], [], (), ""
        for grid in self.grids.values():
            grid.set_rows([])
        self.count.setText("")
        self.sync()

    def _survey(self, glyphs: list[Any]) -> tuple[list[Any], list[Any], list[str]]:
        masters = self.tool.scope(get(self.scope.currentIndex) == 1)
        facts = widths.auto_facts(self.tool.package)
        entries = widths.survey(glyphs, masters, self.planner(glyphs, masters), facts, self._component_notes)
        work = widths.pending(entries)
        dependants = widths.metrics_panel.auto_dependants(
            facts, (e.glyph.name for e in work)
        )
        return entries, work, dependants

    def refresh(self) -> None:
        tool = self.tool
        if not self._stepping:
            self._component_notes = {}
        self.show_mode()
        self.clear()
        self.fill_scope(self.scope)
        if tool.package is None:
            self.subtitle.setText("Open a font first.")
            return
        glyphs = self.target_glyphs()
        if not glyphs:
            self.subtitle.setText(self.empty_message())
            return
        self.entries, work, dependants = self._survey(glyphs)
        shown = widths.fingerprint(work)
        names = frozenset(e.glyph.name for e in work)
        if names != self.override_for or dependants != self.dependants:
            self.dependants = dependants
            self.allow.setChecked(False)
            self.override_for = names
        self.note = widths.metrics_panel.rebuild_note(dependants)
        listed = list(dict.fromkeys(g.name for g in glyphs))
        more = " …" if len(listed) > SHOWN_NAMES else ""
        self.subtitle.setText(
            f"{self.hint()} ({', '.join(listed[:SHOWN_NAMES])}{more})"
        )
        grid = self.grids[self.mode()]
        blank = ("",) * len(self.MODES[0][2])
        rows = []
        for entry in self.entries:
            if entry.plan is None or entry.plan.changed:
                values = entry.plan.cells if entry.plan else blank
                cells = (entry.master, *values, entry.note)
                rows.append((entry.glyph.name, entry.master, cells))
        grid.set_rows(rows)
        self.work, self.shown = work, shown
        self.sync()

    def _filtered(self) -> bool:
        grid = self.grids[self.mode()]
        return grid.proxy.rowCount() != len(grid.rows)

    def ready(self) -> bool:
        """Apply flushes any pending preview before rechecking the plan."""
        return (
            (bool(self.work) or get(self._timer.isActive))
            and not self._filtered()
            and (not self.note or bool(get(self.allow.isChecked)))
        )

    def sync(self) -> None:
        """Enable Apply only for a non-empty plan that is not refused; say why in the count line."""
        blocked = bool(self.note) and not get(self.allow.isChecked)
        self.allow.setVisible(bool(self.note))
        self.apply_button.setEnabled(self.ready())
        self.update_footer()
        if not self.entries:
            return
        text = (
            f"{widths.plural(len(self.work), 'layer')} will change"
            if self.work
            else "Nothing to change"
        )
        if self._filtered():
            text = "Clear the filter to review all rows before applying changes."
        elif blocked:
            text = f'Refused. {self.note}. Tick "{widths.metrics_panel.ALLOW_AUTO_LABEL}" to go on.'
        elif self.note:
            text += f" · {self.note}"
        self.count.setText(text)

    def row_chosen(self, name: str, master: Any) -> None:
        show_glyph(self.tool, name, master)

    def apply(self) -> bool:
        """Write the shown plan as one Undo step, then re-read every tab."""
        if get(self._timer.isActive):
            reviewed = {(e.glyph.name, e.master) for e in self.entries}
            self.reload_view()
            if not self.ready():
                return False
            if {(e.glyph.name, e.master) for e in self.entries} != reviewed:
                self.tool.say(
                    "The selected glyphs or masters changed. Review the new list, then apply again."
                )
                return False
        if self._filtered():
            return False
        work, shown = self.work, self.shown
        skipped = widths.metrics_panel.auto_skipped(self.entries)
        allow = bool(get(self.allow.isChecked)) and self.override_for == frozenset(
            e.glyph.name for e in work
        )

        def write() -> bool:
            done = widths.apply(
                self.tool, self.undo_action(), work, shown, allow_bases=allow
            )
            # A refusal is in the shell status line; keep it (or the result) after the re-read.
            status = self.tool.status if done else get(self.tool.shell.status.text)
            if done and allow and self.note:
                status += f" · {self.note}"
            if skipped:
                status += f" · {skipped} layers skipped (auto)"
            self.tool.reload()
            self.tool.say(status)
            return done

        return bool(self.run(write))


__all__ = ["LayerPanel", "show_glyph"]
