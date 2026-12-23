# this_file: src/fontlabapp/fonts/identity_tools/font_identity/version.py
# SPDX-License-Identifier: Apache-2.0
# FLM: Font Info · Bump Font Version
"""Bump the numeric version and version name; optionally append a dated font note.

What it does:
    Open with a font active. Choose a major or minor bump and optional dated notes,
    review the field changes, then choose Apply. Minor 999 carries into the major.
    Version fields are global; notes are appended to each master's existing note.
    The edit is undoable. Reopen the panel after switching fonts.

How it works:
    Plan a bounded numeric version and matching version name. Optionally
    append a dated note to every master's existing note; keep the fields
    staged until Apply.

Why this design:
    Version naming and numeric metadata must agree, while an optional history
    note must not replace existing master notes.

How to use:
    Run Font Info > Bump Font Version. Choose major or minor and the dated-
    note option, inspect all proposed changes and press Apply once for the
    intended increment.

Benefit:
    Update related version metadata together and retain the previous note
    content.
"""

from datetime import date
from typing import Any
import fontlabapp as ap
from fontlabapp import _native
from fontlabapp.qt.properties import value
from fontlabapp.qt.help import set_help
from fontlabapp.core.scripting import (
    font_info_dialog_type,
    write_font_info,
)


qt = _native("PythonQt")

fontlab = ap.fontlab
QtCore, QtGui = qt.QtCore, qt.QtGui

TITLE = "Bump Font Version"
TAB = "Bump Font Version"
KEY = "fontinfo_version_bumper"


def write_changes(package: Any, changes: list[tuple]) -> dict[str, int]:
    """Apply this tool's explicit validated metadata plan using shared history."""
    return write_font_info(package, changes, undo_name=TITLE)


LABELS = {
    "versionMajor": "Major version",
    "versionMinor": "Minor version",
    "openTypeNameVersion": "Version name",
    "note": "Note",
}


def bumped(major: int, minor: int, mode: str) -> tuple[int, int]:
    """Calculate a bounded integer version, carrying the minor at 999."""
    if (
        mode not in ("minor", "major")
        or not isinstance(major, int)
        or not isinstance(minor, int)
        or not 0 <= minor <= 999
        or not 0 <= major <= 65535
    ):
        msg = "Version must have major 0–65535 and minor 0–999."
        raise ValueError(msg)
    new = (
        (major + 1, 0)
        if mode == "major"
        else (major + (minor == 999), (minor + 1) % 1000)
    )
    if new[0] > 65535:
        msg = "The major version would exceed 65535."
        raise ValueError(msg)
    return new


def version_plan(package: Any, mode: Any, dated: Any, day: Any) -> Any:
    """Plan numeric version, naming and optional notes across masters."""
    major, minor = bumped(int(package.versionMajor), int(package.versionMinor), mode)
    name = f"Version {major}.{minor:03d}"
    values = {"versionMajor": major, "versionMinor": minor, "openTypeNameVersion": name}
    changes = [
        (None, key, getattr(package.info, key), value) for key, value in values.items()
    ]
    if dated:  # the note is stored per master (measured): append the line to every master's note
        original = package.master
        try:
            for master in package.masters:
                package.setMaster(master)
                old = str(package.info.note or "")
                changes.append(
                    (
                        master,
                        "note",
                        old,
                        old + ("\n" if old else "") + f"{day}: {name}",
                    ),
                )
        finally:
            package.setMaster(original)
    return changes


def run(package: Any, mode: Any, dated: Any, day: Any) -> Any:
    """Build and apply one numeric-version, naming and optional-note plan."""
    return write_changes(package, version_plan(package, mode, dated, day))


FontInfoDialog = font_info_dialog_type()


class Dialog(FontInfoDialog):
    uses_page = True

    def __init__(self, parent: Any = None) -> None:
        """Open the shared Font Info panel with this tool's controls and preview."""
        FontInfoDialog.__init__(
            self,
            parent,
            title=TITLE,
            subtitle="Update the version number and version name together.",
            key=KEY,
        )

    def setup(self) -> None:
        """Build all original controls and connect owned signals."""
        self.mode = QtGui.QComboBox()
        self.mode.addItems(["Minor (+0.001)", "Major (+1)"])
        self.date_note = QtGui.QCheckBox("Add to all master notes")
        self.date_note.setChecked(True)
        self.form.addWidget(self.mode, 0, 0)
        self.form.addWidget(self.date_note, 0, 1)
        self.form.setColumnStretch(1, 1)
        set_help(
            self.mode,
            "Version increment",
            "Minor adds 0.001 to the font version, so 1.999 becomes 2.000. Major adds one to the major number and resets the minor number to zero.",
        )
        set_help(
            self.date_note,
            "Add to all master notes",
            "Appends today’s date and the new version to every master’s note. Existing text stays in place.",
        )
        self.table.setMinimumHeight(0)
        self.table.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        set_help(
            self.table,
            "Version changes",
            "Compares the current and proposed font versions. Each master has its own row if you include notes.",
        )
        self._connect(self.mode.currentIndexChanged, lambda *a: self.refresh())
        self._connect(self.date_note.toggled, lambda *a: self.refresh())

    def changes(self) -> Any:
        """Build explicit per-master changes from the selected controls."""
        return version_plan(
            self.package,
            "major" if value(self.mode, "currentIndex") else "minor",
            self.date_note.isChecked(),
            date.today().isoformat(),  # noqa: DTZ011 - user-local calendar note
        )

    def refresh(self) -> None:
        """Validate and display a complete preview before enabling Apply."""
        self._preview_valid = False
        self.apply_button.setEnabled(False)
        if self.package is None:
            return
        self.ensure_font()
        self._plan = self.changes()
        self.rows(
            ["Field", "Current", "Proposed"],
            [
                (LABELS[k] if m is None else f"{LABELS[k]} · {m}", old, new)
                for m, k, old, new in self._plan
            ],
        )
        self.apply_button.setEnabled(True)
        self.status.setText("Minor uses three digits; existing notes are preserved.")
        self._preview_valid = True

    def apply(self) -> None:
        """Apply the last successful preview to its original font."""
        self.ensure_preview()
        self.last_result = write_changes(self.package, self._plan)
        self.refresh()
        self.status.setText(
            "Updated the version. The table now shows the next version."
        )


def panel_type() -> type:
    """Add studio sorting and keyboard access without changing the retained action API."""

    class StudioDialog(Dialog):
        def rows(self, headings: Any, rows: Any) -> None:
            """Refill before sorting; retain numeric indices and keyboard row access."""
            self.table.setSortingEnabled(False)
            super().rows(headings, rows)
            self.table.horizontalHeader().setSectionResizeMode(
                QtGui.QHeaderView.Interactive
            )
            self.table.setSelectionBehavior(QtGui.QAbstractItemView.SelectRows)
            self.table.setSelectionMode(QtGui.QAbstractItemView.SingleSelection)
            self.table.setFocusPolicy(QtCore.Qt.StrongFocus)
            for row, values in enumerate(rows):
                for column, value in enumerate(values):
                    if isinstance(value, (int, float)):
                        self.table.item(row, column).setData(QtCore.Qt.EditRole, value)
            self.table.setSortingEnabled(True)

    return StudioDialog


def main() -> Any:
    """Open Font Identity at this tool."""
    from fontlabapp.studios.font_identity.app import show

    return show(tab=TAB)


if __name__ == "__main__":
    main()
