# this_file: examples/demos/Widgets/Fly Window Demo.py
# SPDX-License-Identifier: Apache-2.0
"""Open a small script window: a glyph preview above one tab, then the buttons.

What: Subclasses fly.ap.fontui.fly.FlyWidget with preview="glyph", so the window
builds a read-only TText (fly.ap.fontui.ttext) with its row of controls. build()
adds one FlyPage that sets the text style and lists the parts of the window.
FlyPalette (fly.ap.fontui.fly_windows) floats it.
Use: Open a font, then run it in the Script panel. Without a font the window
says so and offers Refresh. Click Close to dismiss it.
Safety: Reads the open font for the preview only. It writes no font, master,
selection, history, preference, Output or clipboard.
"""

TITLE = "Fly Window Demo"

PARTS = (
    ("fly.ap.fontui.fly", "the window content: preview, tabs, status, buttons"),
    ("fly.ap.fontui.fly_page", "the areas of one tab and its inputs"),
    ("fly.ap.fontui.fly_windows", "the floating and the modal window"),
    ("fly.ap.fontui.hosting", "the same content in a dialog a tool already owns"),
    ("fly.ap.fontui.ttext", "the preview"),
    ("fly.ap.fontui.ttext_bar", "the controls below the preview"),
    ("fly.ap.fontui.ttext_model", "lines, style and layout of the preview"),
    ("fly.ap.fontui.ttext_paint", "the drawing of the preview"),
)

_KEEP: list = []  # Keeps the floating window alive after main() returns.


def main() -> None:
    """Show the window."""
    import fly
    from fly.ap.fontui.fly import FlyWidget
    from fly.ap.fontui.fly_windows import FlyPalette
    from fly.ap.fontui.ttext_model import SPACING

    gui = fly.qt.QtGui

    class Demo(FlyWidget):
        def build(self) -> None:
            page = self.add_page("Parts")
            for module, role in PARTS:
                page.process.addWidget(gui.QLabel(f"{module}: {role}", page.widget))
            page.process.addStretch(1)
            if self.preview is not None:
                self.preview.set_style(SPACING, mode="glyph")

    window = Demo(TITLE, preview="glyph")
    palette = FlyPalette(window)
    _KEEP[:] = [palette]
    palette.show()


if __name__ == "__main__":
    main()
