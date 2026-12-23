# this_file: src/fontlabapp/glyphs/identity_tools/glyph_identity/duplicate_unicodes.py
# Source route: Scriptmix Scripts/Names/Duplicate Unicodes.py; retain original provenance.
# SPDX-License-Identifier: Apache-2.0
"""Find shared Unicode assignments across the whole current font and remove chosen pairs.

Expanded codepoint groups preserve font order and prefer the first primary owner
as keeper. Untick any row to keep its code, or tick the keeper too. Rescan resets
the preview; Remove ticked writes only the checked assignments and refreshes.
Requires Fly and App1.2.0. No glyph geometry or selection is edited.

Close all Glyph editors and activate the Font window before applying. Changed sources, pending native glyph
updates, automatic targets/dependants or surviving repeated-code lists that the
native setter would collapse refuse before history. One final history batch is
used; a partial failure diagnoses Edit > Undo. Full native history/font/reopen
preservation remains unqualified; no UpdateAll or fgGlyph conversion is used.
"""

from typing import Any


def studio_panel(parent: Any) -> Any:
    """Explain the shared editor’s checkboxes in the Duplicates tab."""
    from fontlabapp.glyphs.unicode.duplicates.ui import dialog_type
    from fontlabapp.qt.help import set_help

    panel = dialog_type()(parent)
    set_help(
        panel.tree,
        "Shared code points",
        "Tick a glyph to remove all occurrences of this code point from it. The glyph stays in the font. "
        "Ticking every glyph in a group removes that character from the font.",
    )
    return panel


def main() -> Any:
    """Open the complete owned editor lazily through the shared App utility."""
    from fontlabapp.glyphs.unicode.duplicates.model import show

    return show()


if __name__ == "__main__":
    main()
