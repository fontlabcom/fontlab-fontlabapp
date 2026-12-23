# this_file: src/fontlabapp/studios/kerning_batch/copy_masters.py
# SPDX-License-Identifier: Apache-2.0
"""Kerning Batch Copy masters tab: Scriptmix Copy Between Masters ("Copy Kerning Between Masters").

What: copy one master's explicit pairs (From, default the current master)
to the ticked target masters, optionally scaled (0–400 %, one decimal,
default 100 %, halves away from zero), in one of three modes: Replace all
pairs (target pairs absent from the source are deleted), Add missing pairs
only, or Overwrite matching pairs, keep others. The plan is the shared
``kerning.edit.model.copy_plan``/``summary``, unchanged; explicit zero and
absence stay distinct. The confirmation is the original's: the
table shows each target's Pairs now, Added, Changed and Removed counts, and
Copy is enabled only when a target is ticked and the plan changes something;
there is no modal box (the original had none). Copy writes exactly the
displayed plan as one ``Kerning Batch: Copy kerning from <source> to
<targets>`` Undo step.
Used by ``fontlabapp.studios.kerning_batch`` (tab builder).
"""

from collections.abc import Collection
from typing import Any

from PythonQt import QtGui

import fontlabapp.fontui as fontui
from fontlabapp.qt.help import set_help

from .._kerning import ERRORS, NO_FONT, Tool
from .._kerning_ui import TABLE_WIDTH, BarText, Panel, combo, get, note, row, spin

TITLE = "Copy Kerning Between Masters"
SHOWN_PAIRS = 3  # pairs in the preview
MODES = [
    ("Replace all pairs", "replace"),
    ("Add missing pairs only", "missing"),
    ("Overwrite matching pairs, keep others", "matching"),
]
MODE_LABELS = {
    "replace": "Replace all pairs",
    "missing": "Add missing pairs",
    "matching": "Overwrite matching pairs",
}


def copy_edits(
    edit: Any,
    pairs: dict,
    source: str,
    targets: list[str],
    mode: str,
    percent: float,
    *,
    unresolved: Collection[tuple] = (),
) -> dict:
    """``{target: {pair: value or None}}`` for each ticked target, from one snapshot's pairs."""
    return {
        target: edit.copy_plan(
            pairs[source], pairs[target], mode, percent, unresolved=unresolved
        )
        for target in targets
    }


def largest(old: dict, new: dict, count: int = SHOWN_PAIRS) -> list[tuple]:
    """The pairs of ``new`` whose value differs most from ``old``; a missing pair counts as 0."""
    size = {pair: abs((value or 0) - old.get(pair, 0)) for pair, value in new.items()}
    return sorted(size, key=lambda pair: (-size[pair], pair))[:count]


class CopyPanel(Panel):
    ACTION = "Copy"

    def __init__(self, tool: Tool) -> None:
        super().__init__(tool)
        self.source = self.page.add_masters(
            mode="one", title="From", on_change=self.contain(self.rebuild)
        )
        set_help(
            self.source.view,
            "From",
            "Copies glyph pairs, class pairs and exceptions from this master. "
            "Its own kerning stays unchanged.",
        )
        self.targets = self.page.add_masters(
            mode="ticks",
            title="To",
            on_change=self.contain(self.toggled),
            on_current=self.contain(self.target_clicked),
        )
        set_help(
            self.targets.view,
            "To",
            "Tick each master that should receive the kerning and check the counts. "
            "Copy makes all the changes in one Undo step without asking again.",
        )
        self.page.inputs.addStretch(1)
        line = QtGui.QHBoxLayout()
        self.layout.addLayout(line)
        self.mode = row(
            self.widget,
            line,
            "Mode",
            combo(self.widget, [MODE_LABELS[key] for _, key in MODES], self.update),
            "Replace deletes pairs missing from the source. Add fills gaps only. "
            "Overwrite changes only pairs that exist in both masters.",
        )
        self.percent = row(
            self.widget,
            line,
            "Scale",
            spin(
                self.widget,
                0.0,
                400.0,
                100.0,
                suffix=" %",
                decimals=1,
                slot=self.update,
            ),
            "Scales copied kerning before rounding to whole font units. "
            "At 100% the values stay the same. Zero values are copied too.",
        )
        line.addStretch(1)
        self.grid = self.table(
            ["Master", "Pairs now", "Added", "Changed", "Removed"], self.row_chosen
        )
        self.grid.view.setMinimumWidth(TABLE_WIDTH)
        self.grid.filter_box.hide()  # one row for each master
        set_help(
            self.grid.view,
            "Changes in each master",
            "Counts the pairs that Copy adds, changes and removes in each ticked master. "
            "Select a row to preview the pairs that change most, above in the source "
            "and below in that master.",
        )
        self.count = BarText(self)
        self.warning = note(self.widget, self.layout)
        self.checked: dict[str, bool] = {}
        self.snapshot: Any = None
        self.edits: dict = {}
        self.shown: str | None = None  # the target in the preview

    def source_master(self) -> str:
        return self.source.current() or ""

    def mode_key(self) -> str:
        return MODES[get(self.mode.currentIndex)][1]

    def chosen_targets(self) -> list[str]:
        return [
            m
            for m in self.tool.masters
            if self.checked.get(m) and m != self.source_master()
        ]

    def set_targets(self, names: list[str]) -> None:
        """Tick exactly these target masters (used by scripts and tests)."""
        self.checked = {m: m in names for m in self.tool.masters}
        self.rebuild()

    def toggled(self) -> None:
        ticked = self.targets.names()
        for master in self.targets.all_names():
            self.checked[master] = master in ticked
        self.update()

    def refresh(self) -> None:
        """After a reload: refill the source masters (current master first chosen), then the targets."""
        tool = self.tool
        previous = self.source.current()
        self.source.set_masters(
            tool.masters, previous if previous in tool.masters else tool.current
        )
        self.rebuild()

    def rebuild(self) -> None:
        """The targets are the masters other than the source; none is ticked at first."""
        others = [m for m in self.tool.masters if m != self.source_master()]
        self.targets.set_masters(
            others, self.targets.current(), [m for m in others if self.checked.get(m)]
        )
        self.update()

    def update(self) -> None:
        """Re-plan from one fresh snapshot and list the counts of each target."""
        tool = self.tool
        self.snapshot, self.edits = None, {}
        self.warning.setText("")
        rows, total, chosen = [], 0, []
        if tool.package is None:
            text = NO_FONT
        else:
            try:
                snapshot = fontui.kerning_snapshot(tool.package)
                source, chosen = self.source_master(), self.chosen_targets()
                edit = tool.backends().edit
                self.edits = copy_edits(
                    edit,
                    snapshot.pairs,
                    source,
                    chosen,
                    self.mode_key(),
                    get(self.percent.value),
                    unresolved=snapshot.unresolved.get(source, ()),
                )
                for master in self.targets.all_names():
                    counts = ("", "", "")
                    if master in self.edits:
                        counts = edit.summary(
                            snapshot.pairs[master], self.edits[master]
                        )
                        total += sum(counts)
                    rows.append(
                        (master, master, (len(snapshot.pairs[master]), *counts))
                    )
                self.snapshot = snapshot
                n = len(chosen)
                text = (
                    f"{total} pair edits in {n} master{'s' if n != 1 else ''}"
                    if chosen
                    else "Tick at least one target master"
                )
                if chosen:
                    self.warning.setText(
                        snapshot.ignored_note([source, *chosen]).strip()
                    )
            except ERRORS as error:
                self.snapshot, self.edits, rows = None, {}, []
                text = f"{tool.app}: {error}"
        self.grid.set_rows(rows)
        self.count.setText(text)
        self.update_footer()
        if self.active():
            self.show_change()

    def row_chosen(self, name: str, master: Any) -> None:
        self.shown = master
        self.show_change()

    def target_clicked(self, master: str) -> None:
        self.shown = master
        self.grid.select(master)

    def own_text(self) -> str:
        return self.count.text()

    def activated(self) -> bool:
        super().activated()
        return self.show_change()

    def show_change(self) -> bool:
        """Preview the pairs that change most in a ticked target, below the same in the source."""
        tool, snapshot = self.tool, self.snapshot
        source = self.source_master()
        if not tool.in_context or snapshot is None or not source:
            return False
        target = self.shown if self.shown in self.edits else next(iter(self.edits), "")
        pairs = largest(snapshot.pairs.get(target, {}), self.edits.get(target, {}))
        masters = [source, target]
        if not pairs:  # nothing is ticked or changes: the strongest pairs of the source
            pairs, masters = largest({}, snapshot.pairs[source]), [source]
        tool.show_pairs(pairs, masters)
        return bool(pairs)

    def ready(self) -> bool:
        """The displayed snapshot must contain a nonempty copy plan."""
        return self.snapshot is not None and any(self.edits.values())

    def apply(self) -> bool:
        """Write the displayed plan as one Undo step, then re-read and report each target's counts."""
        edits, snapshot, source = self.edits, self.snapshot, self.source_master()

        def write() -> bool:
            edit = self.tool.backends().edit
            result = {
                m: edit.summary(snapshot.pairs[m], changes)
                for m, changes in edits.items()
            }
            done = self.tool.write(
                self.ACTION,
                f"kerning from {source} to {', '.join(edits)}",
                edits,
                snapshot,
            )
            self.tool.reload()
            self.tool.say(
                "Copied: "
                + " · ".join(f"{m} +{a} ~{c} −{r}" for m, (a, c, r) in result.items())
                + snapshot.ignored_note([source, *edits])
                if done
                else f"{self.tool.app}: nothing changed."
            )
            return done

        done = bool(self.run(write))
        if not done:
            self.snapshot, self.edits = None, {}
            self.update_footer()
        return done


__all__ = ["MODES", "TITLE", "CopyPanel", "copy_edits", "largest"]
