# this_file: src/fontlabapp/studios/anchor_transfer/_panel.py
# SPDX-License-Identifier: Apache-2.0
"""The dry-run tab shared by From glyph, Between masters, From components and CSV import.

What: ``AnchorPanel`` plans once on Refresh (or when an option changes)
with ``transfer.dry_run``, lists exactly the anchor edits Apply will write
("Glyph", "Master", "Anchor", "Current", "New"; real glyph and master in
every row, so choosing a row loads it in the TGlyph preview), says why Apply
is off, and on Apply writes the shown plan through ``transfer.apply`` (one
``Anchor Transfer: <action> <subject>`` Undo step; a live plan that differs
from the dry run is refused with "press Refresh"). "Edit bases of automatic
glyphs" is off by default and resets whenever the refused glyph set
changes. Used by the tabs of ``fontlabapp.studios.anchor_transfer``.
"""

from collections.abc import Callable
from typing import Any

from PythonQt import QtGui

from fontlabapp.qt.help import set_help

from .._kerning import Tool
from .._kerning_ui import Panel, button, check, get
from .._tool_page import SelectionInput, TabText
from . import transfer

SHOWN_NAMES = 8
COLUMNS = ["Glyph", "Master", "Anchor", "Current", "New"]
SCALE_HELP = (
    "Adjusts horizontal anchor positions in proportion to each glyph’s advance width. "
    "A zero-width source keeps its x coordinates. Vertical positions are never scaled."
)


def show_glyph(tool: Tool, name: str, master: Any) -> None:
    """Load ``name`` on ``master`` in the TGlyph preview."""
    if tool.preview is not None and name:
        tool.preview.load(name, master or None)


class TransferPanel(Panel):
    """Keep preview errors on their own tab, even when Refresh reads every tab."""

    def failed(self, error: BaseException) -> None:
        self.clear()
        self.subtitle.setText(f"{self.tool.app}: {error}")

    def changes(self, columns: list[str], text: str) -> None:
        self.grid = self.table(columns, self.row_chosen)
        # Each row carries its master separately from the other values.
        self.grid.layer_column = True
        set_help(self.grid.view, "Anchor changes", text)
        set_help(
            self.grid.filter_box,
            "Filter",
            "Shows only rows containing the text you type. Clear the filter before applying changes.",
        )
        self.count = TabText(self.tool.shell, self.widget)
        self.apply_button = button(self.widget, self.layout, self.ACTION, self.apply)
        filtered = self.contain(self.sync)
        self.grid.filter_box.textChanged.connect(lambda *args: filtered())

    def filter_active(self) -> bool:
        """Whether the table currently hides rows from the checked plan."""
        return bool(str(get(self.grid.filter_box.text)).strip())

    def require_unfiltered(self) -> None:
        """Never write a complete plan behind a filtered table."""
        if self.filter_active():
            raise ValueError(
                "Clear Filter before Apply so every changed row is visible."
            )


class AnchorPanel(TransferPanel):
    """A planned anchor edit; subclasses set ``ACTION``/``UNDO`` and fill in the hooks."""

    ACTION = "Apply"
    #: The Undo label's action ("copy anchors", ...).
    UNDO = ""
    #: The tab works on the Font window selection and lists it at the left.
    USES_SELECTION = False
    selection: Any = None

    def __init__(self, tool: Tool) -> None:
        super().__init__(tool)
        self.ready = False  # option slots fire while the controls are built
        if self.USES_SELECTION:
            self.selection = SelectionInput(
                self.widget,
                read=self.contain(self.refresh),
                on_current=lambda name: show_glyph(self.tool, name, self.tool.current),
            )
            self.page.inputs.addWidget(self.page.embed(self.selection), 2)
            self.page.inputs.addWidget(self.subtitle)
        form = QtGui.QVBoxLayout()
        self.layout.addLayout(form)
        self.build_controls(form)
        self.changes(
            COLUMNS,
            "Compare current and new anchor coordinates in font units. "
            "Select a row to see the glyph in that master. "
            "Every row that Apply will change is shown in the table.",
        )
        self.allow = check(
            self.widget,
            self.layout,
            transfer.ALLOW_AUTO_LABEL,
            False,
            self.contain(self.sync),
            help="Allows changes to bases of automatic glyphs. FontLab rebuilds those glyphs "
            "and Undo cannot restore their previous anchors and locks.",
        )
        self.dry = transfer.Dry()
        self.glyphs: list[Any] = []
        self.override_for: frozenset[str] = frozenset()
        self.ready = True

    # hooks -------------------------------------------------------------------
    def build_controls(self, form: Any) -> None:  # pragma: no cover - overridden
        pass

    def target_glyphs(self) -> list[Any]:
        """The Font window selection (the originals' default)."""
        return transfer.find_glyphs(self.tool.package, self.tool.selected_names())

    def masters(self) -> list[str]:  # pragma: no cover - overridden
        raise NotImplementedError

    def planner(
        self, glyphs: list[Any], masters: list[str]
    ) -> Callable[..., list[Any]]:  # pragma: no cover
        raise NotImplementedError

    def empty_message(self) -> str:
        return "Select glyphs in the Font window, then press Refresh."

    def summary(self) -> str:
        """The count line for a plan with work; subclasses may name their source."""
        return f"{transfer.anchor_writer.plural(self.dry.anchors, 'anchor change')} on " \
               f"{transfer.anchor_writer.plural(len(self.dry.work), 'layer')}"  # fmt: skip

    def undo_action(self) -> str:
        """The current plan's action in the native Undo label."""
        return self.UNDO

    # state -------------------------------------------------------------------
    def clear(self) -> None:
        self.clear_plan()

    def clear_plan(self) -> None:
        """Invalidate the preview without discarding the source choices."""
        self.dry, self.glyphs = transfer.Dry(), []
        self.grid.set_rows([])
        self.count.setText("")
        self.sync()

    def plan(self, *, reuse_facts: bool = False) -> transfer.Dry | None:
        """One dry run from the live font and the current options; None when there is nothing to plan."""
        tool = self.tool
        if tool.package is None:
            self.subtitle.setText("Open a font first.")
            return None
        glyphs = self.target_glyphs()
        if not glyphs:
            self.subtitle.setText(self.empty_message())
            return None
        masters = self.masters()
        planner = self.planner(glyphs, masters)
        self.glyphs = glyphs
        facts = self._facts if reuse_facts else None
        if facts is None:
            facts = transfer.auto_facts(tool.package)
            if reuse_facts:
                self._facts = facts
        dry = transfer.dry_run(glyphs, masters, planner, facts)
        dry.shown = (dry.shown, tuple(glyph.name for glyph in glyphs), tuple(masters))
        return dry

    def intro(self) -> str:
        count = len(self.glyphs)
        names = ", ".join(g.name for g in self.glyphs[:SHOWN_NAMES]) + (
            " …" if count > SHOWN_NAMES else ""
        )
        return f"{count} glyph{'s' if count != 1 else ''}: {names}"

    def refresh(self) -> None:
        if not self.ready:
            return
        self.clear_plan()
        try:
            dry = self.plan()
        finally:
            if self.selection is not None:
                self.selection.set_names(glyph.name for glyph in self.glyphs)
        if dry is None:
            return
        self.dry = dry
        self.subtitle.setText(self.intro())
        if self.selection is not None:
            self.subtitle.hide()  # the list at the left says the same
        if dry.bases != self.override_for:
            self.allow.setChecked(False)
            self.override_for = dry.bases
        self.grid.set_rows(dry.rows)
        self.sync()

    def sync(self) -> None:
        """Enable Apply only for a non-empty plan that is not refused; say why in the count line."""
        dry = self.dry
        blocked = bool(dry.bases) and not get(self.allow.isChecked)
        self.allow.setVisible(bool(dry.bases))
        self.apply_button.setEnabled(
            bool(dry.work)
            and not dry.problem
            and not blocked
            and not self.filter_active()
        )
        if not dry.rows and not dry.problem:
            if self.glyphs:
                self.count.setText("Nothing to change")
            return
        text = self.summary() if dry.work else "Nothing to change"
        if dry.skipped:
            text += f" · {transfer.anchor_writer.plural(len(dry.skipped), 'auto layer')} skipped"
        if dry.problem:
            text = f"Refused. {dry.problem}"
        elif blocked:
            text = f'Refused. {dry.note}. Tick "{transfer.ALLOW_AUTO_LABEL}" to go on.'
        elif dry.note:
            text += f" · {dry.note}"
        if self.filter_active():
            text = "Clear Filter before Apply. " + text
        self.count.setText(text)

    def row_chosen(self, name: str, master: Any) -> None:
        show_glyph(self.tool, name, master)

    def apply(self) -> bool:
        """Write the shown plan as one Undo step, then re-read every tab."""
        dry = self.dry
        allow = bool(get(self.allow.isChecked)) and self.override_for == dry.bases

        def write() -> bool:
            self.require_unfiltered()
            done = transfer.apply(
                self.tool, self.undo_action(), dry, self.plan, allow_bases=allow
            )
            # A refusal is in the shell status line; keep it (or the result) after the re-read.
            status = self.tool.status if done else get(self.tool.shell.status.text)
            self.tool.reload()
            self.tool.say(status)
            return done

        done = self.run(write)
        if done is None and get(self.apply_button.isEnabled):
            # A failed live check must not leave the old preview actionable.
            self.clear()
            self.subtitle.setText(self.tool.status)
            self.update_footer()
        return bool(done)


__all__ = ["COLUMNS", "AnchorPanel", "show_glyph"]
