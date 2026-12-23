# this_file: examples/demos/Masters/Background Tools Demo.py
# SPDX-License-Identifier: Apache-2.0
"""Preview changes to glyph backgrounds.

What: Opens fontlabapp.studios.background_tools. Its pages in
fontlabapp.fontui.background_tools use fontlabapp.masters.background.outline,
fontlabapp.masters.background.broadcast and fontlabapp.masters.background.transform.
Use: Select glyphs to copy outlines or transform backgrounds. To replace
backgrounds across the font, select whole contours in a Glyph window first.
Safety: Check the chosen masters and skipped layers. Apply replacements in
the Font window so Edit > Undo covers every changed glyph.

For foreground transforms, see fontlabapp.fontui.outline_studios.
It uses fontlabapp.fontui.outline_group to keep the rotation and reflection
previews separate.
"""

TITLE = "Background Tools Demo"


def main() -> None:
    """Open Background Tools, or say why it did not open."""
    import fly
    from fly.ap.qt.dialogs import run_standard_message_box
    from fly.ap.studios.background_tools import show

    try:
        show()
    except (ImportError, ValueError, RuntimeError) as error:
        qt = fly.qt
        parent = fly.fl.MainWindow()
        kind = qt.QtGui.QMessageBox
        run_standard_message_box(
            qt,
            parent,
            TITLE,
            f"Background Tools did not open: {error}",
            "Warning",
            kind.Ok,
        )


if __name__ == "__main__":
    main()
