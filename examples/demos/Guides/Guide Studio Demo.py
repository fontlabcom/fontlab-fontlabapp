# this_file: examples/demos/Guides/Guide Studio Demo.py
# SPDX-License-Identifier: Apache-2.0
"""Preview and change glyph guides.

What: Opens fontlabapp.studios.guide_studio. Its controls in
fontlabapp.fontui.guide_studio use fontlabapp.guides.rewrite.studio
to compare selected layers before writing.
Use: Select glyphs, then copy guides between masters, edit the first glyph,
create a grid or perpendicular guides, or clear guides by direction and name.
Safety: Inspect the preview and scope before applying. Each write uses one
Undo step. Grid, copy, edit and clear leave hints intact.
"""

TITLE = "Guide Studio Demo"


def main() -> None:
    """Open Guide Studio, or say why it did not open."""
    import fly
    from fly.ap.qt.dialogs import run_standard_message_box
    from fly.ap.studios.guide_studio import show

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
            f"Guide Studio did not open: {error}",
            "Warning",
            kind.Ok,
        )


if __name__ == "__main__":
    main()
