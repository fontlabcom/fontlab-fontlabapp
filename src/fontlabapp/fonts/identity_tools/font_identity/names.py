# this_file: src/fontlabapp/fonts/identity_tools/font_identity/names.py
# SPDX-License-Identifier: Apache-2.0
# FLM: Font Info · Names & Credits
"""Edit family, style, credits and version naming for the current font.

What it does:
    Family, designer, copyright and version name are font-wide; the style name belongs
    to the current master (FontLab stores it per master). A table previews the changed
    fields before Apply.

    Open with a font active. Edit the fields, review the table, then choose Apply.
    Blank family or style names and invalid version text disable Apply. The undoable
    edit leaves outlines and other masters' style names intact. Reopen after changing
    the active master or font so the displayed style scope stays explicit.

How it works:
    Validate all single-line naming fields and stage explicit font-wide or
    current-master metadata changes. Apply through the shared Font Info
    history writer.

Why this design:
    Style is master-specific while family and credit fields are global, so the
    preview must keep their scopes distinct.

How to use:
    Run Font Info > Names and Credits. Edit the fields, review the changed-
    field table and press Apply. Reopen after changing font or master before
    editing that master's style.

Benefit:
    Update related naming and credit metadata together while retaining
    outlines and other masters' style names.
"""

import re
from typing import Any
import fontlabapp as ap
from fontlabapp import _native
from fontlabapp.qt.properties import value
from fontlabapp.qt.help import escape_help, set_help
from fontlabapp.core.scripting import (
    font_info_dialog_type,
    write_font_info,
)


qt = _native("PythonQt")

fontlab = ap.fontlab
QtCore, QtGui = qt.QtCore, qt.QtGui

TITLE = "Names & Credits"
TAB = "Names and Credits"
KEY = "fontinfo_names_editor"


def write_changes(package: Any, changes: list[tuple]) -> dict[str, int]:
    """Apply this tool's explicit validated metadata plan using shared history."""
    return write_font_info(package, changes, undo_name=TITLE)


FIELDS = [
    ("familyName", "Family"),
    ("styleName", "Style"),
    ("openTypeNameDesigner", "Designer"),
    ("copyright", "Copyright"),
    ("openTypeNameVersion", "Version name"),
]

FIELD_HELP = {
    "familyName": "The family name for the whole font. Give the family a name before applying changes.",
    "styleName": "The style name for this master only. Reopen the window to edit a different master.",
    "openTypeNameDesigner": "Credits the designer in the font’s OpenType names. Clear the field to remove the credit.",
    "copyright": "The copyright notice for the whole font. Keep the notice on one line.",
    "openTypeNameVersion": "Start with Version and a number, such as Version 1.002. Editing this name leaves the numeric version unchanged.",
}


def validate_names(values: dict[str, str]) -> dict[str, str]:
    """Require nonempty family/style and valid single-line naming."""
    for field in ("familyName", "styleName"):
        if not values[field].strip():
            msg = "Family and style must not be blank."
            raise ValueError(msg)
    if any(any(ord(c) < 32 for c in text) for text in values.values()):
        msg = "Use single-line text without control characters."
        raise ValueError(msg)
    if not re.fullmatch(
        r"Version [0-9]+\.[0-9]{1,3}(?:[ ;].*)?",
        values["openTypeNameVersion"],
    ):
        msg = "Version name must start with Version major.minor (1–3 minor digits)."
        raise ValueError(
            msg,
        )
    return values


def run(package: Any, values: Any) -> Any:
    """Validate naming text and apply one font-wide/current-master plan."""
    validate_names(values)
    return write_changes(
        package,
        [
            (
                package.master if k == "styleName" else None,
                k,
                getattr(package.info, k) or "",
                v,
            )
            for k, v in values.items()
        ],
    )


FontInfoDialog = font_info_dialog_type()


class Dialog(FontInfoDialog):
    uses_page = True
    MASTER_BOUND = True

    def __init__(self, parent: Any = None) -> None:
        """Open the shared Font Info panel with this tool's controls and preview."""
        FontInfoDialog.__init__(
            self,
            parent,
            title=TITLE,
            subtitle="Style applies to the current master. The other fields apply to the whole font.",
            key=KEY,
        )

    def setup(self) -> None:
        """Build all original controls and connect owned signals."""
        self.table.setMinimumHeight(0)
        self.table.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        set_help(
            self.table,
            "Name changes",
            "Compares your edits with the current names and credits. Only changed fields appear here.",
        )
        self.fields = {}
        for row, (field, title) in enumerate(FIELDS):
            edit = QtGui.QLineEdit(
                str(getattr(self.package.info, field) or "") if self.package else "",
            )
            self.fields[field] = edit
            if (
                field == "styleName" and self.package
            ):  # style name is stored per master (measured)
                title = f"Style ({self.package.master})"
            label = QtGui.QLabel(title)
            label.setWordWrap(True)
            self.form.addWidget(label, row, 0)
            self.form.addWidget(edit, row, 1)
            set_help(edit, escape_help(title), FIELD_HELP[field], label=label)
            self._connect(edit.textChanged, lambda *a: self.refresh())

    def values(self) -> Any:
        """Read and validate the complete names form."""
        return validate_names(
            {key: value(edit, "text") for key, edit in self.fields.items()}
        )

    def refresh(self) -> None:
        """Validate and display a complete preview before enabling Apply."""
        self._preview_valid = False
        self.apply_button.setEnabled(False)
        if self.package is None:
            return
        self.ensure_font()
        values = self.values()
        changes = [
            (label, getattr(self.package.info, field) or "", values[field])
            for field, label in FIELDS
            if (getattr(self.package.info, field) or "") != values[field]
        ]
        self._plan = [
            (
                self.preview_master if field == "styleName" else None,
                field,
                getattr(self.package.info, field) or "",
                values[field],
            )
            for field, _ in FIELDS
        ]
        self.rows(["Field", "Current", "Proposed"], changes)
        self.apply_button.setEnabled(bool(changes))
        self.status.setText(
            f"Fields to change: {len(changes)}"
            if changes
            else "Edit a field to see it in the list.",
        )
        self._preview_valid = True

    def apply(self) -> None:
        """Apply the last successful preview to its original font."""
        self.ensure_preview()
        self.last_result = write_changes(self.package, self._plan)
        self.refresh()
        self.status.setText(f"Applied {self.last_result['changed']} fields")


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
