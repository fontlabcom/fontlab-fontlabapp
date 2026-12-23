# this_file: src/fontlabapp/glyphs/identity_tools/glyph_identity/batch_rename.py
# Source route: Scriptmix Scripts/Names/Batch Rename.py; retain original provenance.
# SPDX-License-Identifier: Apache-2.0
# Adapted from the archived Apache-2.0 FontLab samples
# Historical source: rescued/samples/names_batch_rename.py; provenance in NOTICE.
# FLM: Names · Batch Rename
"""Find and replace in glyph names, with a live preview and strict checks.

WHAT: A non-modal panel takes a Find text (plain or regular expression) and a
Replace text. It lists every glyph whose name would change, with the new name
and a check result. Rename applies all rows that pass.

HOW: The script scans the font on open and on Reload, and again before the
write. A row passes only when the new name is valid, does not exist, is not the
target of another row, and the glyph is not tied to an auto layer. The write is
one Undo step. The rename uses the font-owned FontGate record, never
flGlyph.fgGlyph. The scan, the refusal policy and the one-step write come from
the shared module fontlabapp.glyphs.names.model. If a write fails part way, every planned
glyph is still notified and stamped, and the message asks you to use Edit >
Undo.

WHY: FontLab would replace an existing glyph that has the new name, so the
script refuses that. FontLab rebuilds auto layers when they are notified (it
turned ecircumflex into a lone "ee" after e was renamed). So the script REFUSES
glyphs that have auto layers and glyphs that are the base of an auto composite,
also through other composites. It never calls UpdateAll (fl#8537) and refuses
to hide queued ids; it discloses their possible date changes. Kerning and
features keep the old
names.

USE: Select glyphs in the Font window. Run the script. Type Find and Replace.
Use \\1 for groups in regular-expression mode. Press Rename. Choose "All
glyphs" to rename across the font.

BENEFIT: Bulk renames (for example uniXXXX to AGL names) are safe, previewed
and reversible with one Edit > Undo.

Credit: adapted from the author's own archived Apache-2.0
FontLab samples. The edit is recorded as one Undo step.
"""

import re
from typing import Any

import fontlabapp.glyphs.names.model as names_edit  # noqa: PLR0402 - fontlabapp.__getattr__ is native

TITLE = "Batch Rename"
KEY = "names_batch_rename"
OPERATION = "rename"  # names_edit refusal policy for this write
RESERVED = frozenset({".notdef", "space"})
VALID_NAME = re.compile(r"^(?![0-9])[A-Za-z0-9_.\-]{1,63}$")


# ------------------------------------------------------------------ core
def replaced(name: str, find: str, replace: str, regex: bool) -> str:
    """Return NAME after one find and replace. Raise re.error for a bad pattern."""
    if not find:
        return name
    return re.sub(find, replace, name) if regex else name.replace(find, replace)


def plan_renames(
    facts: names_edit.Facts, pairs: list[tuple[str, str]]
) -> list[tuple[str, str, str]]:
    """Return (old, new, status) for each pair whose name changes.

    Status is "ok" or the first reason the rename is refused, checked in this
    order: reserved glyph (.notdef, space), invalid name, auto-layer link, name
    exists, duplicate target.
    """
    rows = [(old, new) for old, new in pairs if new != old]
    targets: dict[str, int] = {}
    for _, new in rows:
        targets[new] = targets.get(new, 0) + 1
    out = []
    for old, new in rows:
        if old in RESERVED:
            status = "reserved glyph"
        elif not VALID_NAME.match(new):
            status = "invalid name"
        elif reason := names_edit.refusal(facts, old, OPERATION):
            status = reason
        elif new in facts.entries:
            status = "exists in font"
        elif targets[new] > 1:
            status = "duplicate target"
        else:
            status = "ok"
        out.append((old, new, status))
    return out


def apply_renames(
    native: Any,
    qtcore: Any,
    package_id: int,
    pairs: list[tuple[str, str]],
    *,
    preview: names_edit.Changes | None = None,
    disclosure: dict[str, Any] | None = None,
) -> list[tuple[str, str]]:
    """Rename every pair that passes the checks. One Undo step. Return [(old, new)].

    Rescan first, so a stale preview cannot rename the wrong glyph. Raise
    ValueError for a switched font (queued updates are disclosed).
    """
    facts = names_edit.fresh_facts(package_id, native=native)
    plan = plan_renames(facts, pairs)
    if preview is not None:
        names_edit.require_same_changes(preview, names_edit.rename_changes(facts, plan))
    todo = [(facts.entries[old], new) for old, new, status in plan if status == "ok"]
    if not todo:
        return []
    renamed: list[tuple[str, str]] = []

    def mutate() -> None:
        for entry, new in todo:
            if not facts.package.renameGlyph(entry.record, new, False):
                raise RuntimeError(f"FontLab refused to rename {entry.name} to {new}.")
            renamed.append((entry.name, new))
            if facts.package.findName(new) is None:
                raise RuntimeError(
                    f"After renaming, {new} is missing; check Edit > Undo."
                )

    _done = names_edit.commit(
        TITLE,
        [entry for entry, _ in todo],
        mutate,
        operation=OPERATION,
        facts=facts,
        native=native,
        stamp=qtcore.QDateTime.currentDateTimeUtc(),
    )
    import fontlabapp.core.edit_guards as _guards

    _guards.disclose(_done, disclosure)
    return renamed


# ------------------------------------------------------------------ panel
def _dialog_type() -> type:
    """Build the panel class lazily. Import Qt and App code only inside FontLab."""
    import PythonQt as qt
    from fontlabapp.qt.help import set_help
    from fontlabapp.core.scripting import names_dialog_type, names_selected_names

    import fontlab as native

    QtCore, QtGui = qt.QtCore, qt.QtGui

    class BatchRename(names_dialog_type()):
        """Modeless find-and-replace renamer with a live preview."""

        def __init__(self, parent: Any = None) -> None:
            super().__init__(parent, TITLE, KEY)
            self.facts: names_edit.Facts | None = None
            self.names: list[str] = []
            self.plan: list[tuple[str, str, str]] = []
            form = QtGui.QGridLayout()
            self.find = QtGui.QLineEdit()
            self.find.setPlaceholderText("text or pattern, e.g. ^uni or \\.alt$")
            self.replace = QtGui.QLineEdit()
            self.replace.setPlaceholderText("replacement, groups as \\1")
            self.regex = QtGui.QCheckBox("Regular expression")
            self.scope = QtGui.QComboBox()
            self.scope.addItem("Selected glyphs (0)")
            self.scope.addItem("All glyphs")
            form.addWidget(QtGui.QLabel("Find"), 0, 0)
            form.addWidget(self.find, 0, 1, 1, 2)
            form.addWidget(QtGui.QLabel("Replace"), 1, 0)
            form.addWidget(self.replace, 1, 1, 1, 2)
            form.addWidget(QtGui.QLabel("Glyphs"), 2, 0)
            form.addWidget(self.scope, 2, 1)
            form.addWidget(self.regex, 2, 2)
            form.setColumnStretch(1, 1)
            self.root.addLayout(form)
            self.table = self.make_table(["Glyph", "New name", "Check"])
            self.table.setSelectionMode(QtGui.QAbstractItemView.NoSelection)
            self.table.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
            self.table.horizontalHeader().setStretchLastSection(True)
            self.root.addWidget(self.table, 1)
            footer = QtGui.QHBoxLayout()
            self.status = QtGui.QLabel()
            self.status.setWordWrap(True)
            footer.addWidget(self.status, 1)
            self.reload_button = QtGui.QPushButton("Refresh")
            self.close_button = QtGui.QPushButton("Close")
            self.apply_button = QtGui.QPushButton("Rename")
            self.apply_button.setDefault(True)
            footer.addWidget(self.reload_button)
            footer.addWidget(self.close_button)
            footer.addWidget(self.apply_button)
            self.root.addLayout(footer)
            set_help(
                self.find,
                "Find",
                "Finds every occurrence of this text in each glyph name. Uppercase and lowercase letters differ.",
            )
            set_help(
                self.replace,
                "Replace",
                "Replaces each match in the glyph name. Leave this empty to delete the matched text.",
            )
            set_help(
                self.regex,
                "Regular expression",
                r"Reads Find as a pattern. For example, ^uni matches the start of a name. Use \1 in Replace for the first group in parentheses.",
            )
            set_help(
                self.scope,
                "Glyphs",
                "Search the last selection read from the Font window or the whole font. With no selection or current glyph, the search starts on all glyphs.",
            )
            set_help(
                self.table,
                "Name changes",
                "A tick marks each name that can change. Conflicts, reserved glyphs and glyphs linked to automatic layers are skipped.",
            )
            for line in (self.find, self.replace):
                self._connect(line.textChanged, lambda *a: self.refresh())
            self._connect(self.regex.toggled, lambda *a: self.refresh())
            self._connect(self.scope.currentIndexChanged, lambda *a: self.refresh())
            self._connect(self.reload_button.clicked, lambda *a: self.reload())
            self._connect(self.apply_button.clicked, lambda *a: self.apply())
            self._connect(self.close_button.clicked, lambda *a: self.close())
            self.reload()

        def invalidate(self) -> None:
            """Also disable Rename when the snapshot is stale."""
            super().invalidate()
            button = getattr(self, "apply_button", None)
            if button is not None:
                button.setEnabled(False)

        def reload(self) -> None:
            """Rescan the font and re-read the selection."""
            try:
                self.facts = names_edit.scan(native)
                self.names = [
                    n for n in names_selected_names() if n in self.facts.entries
                ]
            except ValueError as error:
                self.facts, self.names = None, []
                self.subtitle.setText(str(error))
            self.scope.setItemText(0, f"Selected glyphs ({len(self.names)})")
            if not self.names:
                self.scope.setCurrentIndex(1)
            self.refresh()

        def refresh(self) -> None:
            """Rebuild the preview from the snapshot and the typed texts."""
            self.changes = {}
            self.table.setSortingEnabled(False)
            try:
                if self.facts is None:
                    self.apply_button.setEnabled(False)
                    self.plan = []
                    self.table.setRowCount(0)
                    return
                self.subtitle.setText(
                    "Kerning and feature code keep the old names. Check components after renaming."
                )
                names = (
                    self.names
                    if self.scope.currentIndex == 0
                    else list(self.facts.entries)
                )
                error = ""
                try:
                    pairs = [
                        (
                            n,
                            replaced(
                                n,
                                self.find.text,
                                self.replace.text,
                                self.regex.isChecked(),
                            ),
                        )
                        for n in names
                    ]
                except re.error as exc:
                    pairs, error = [], f"Pattern error: {exc}"
                self.plan = plan_renames(self.facts, pairs)
                accent = QtGui.QColor(self.palette.color(QtGui.QPalette.Link))
                self.table.setRowCount(len(self.plan))
                for row, (old, new, status) in enumerate(self.plan):
                    for column, text in enumerate(
                        (old, new, "✓" if status == "ok" else status)
                    ):
                        item = QtGui.QTableWidgetItem(text)
                        if column in (1, 2) and status == "ok":
                            item.setForeground(QtGui.QBrush(accent))
                        self.table.setItem(row, column, item)
                self.changes = names_edit.rename_changes(self.facts, self.plan)
                good = len(self.changes)
                refused = len(self.plan) - good
                self.apply_button.setEnabled(good > 0)
                if error:
                    self.status.setText(error)
                elif not self.find.text:
                    self.status.setText(
                        f"Type the text to find in {len(names)} glyph name{'s' if len(names) != 1 else ''}."
                    )
                else:
                    note = f" · {refused} refused" if refused else ""
                    self.status.setText(
                        f"{good} glyph{'s' if good != 1 else ''} to rename{note}"
                    )
            finally:
                self.table.setSortingEnabled(True)

        def apply(self) -> None:
            """Rename the passing rows. One Undo step."""
            import fontlabapp.core.edit_guards as result_guards

            disclosure = {"pending_updates": (), "pending_note": ""}
            pairs = [(old, new) for old, new, _ in self.plan]
            renamed = apply_renames(
                native,
                QtCore,
                self.facts.package_id if self.facts else -1,
                pairs,
                preview=self.changes,
                disclosure=disclosure,
            )
            self.last_result = {"renamed": renamed}
            self.last_result.update(disclosure)
            self.reload()
            self.status.setText(
                result_guards.append_note(
                    (f"Renamed {len(renamed)} glyph{'s' if len(renamed) != 1 else ''}"),
                    disclosure,
                )
            )

    return BatchRename


def main() -> Any:
    """Open or replace the Batch Rename panel."""
    from fontlabapp.core.scripting import show_script_dialog

    return show_script_dialog(_dialog_type(), KEY)


if __name__ == "__main__":
    main()
