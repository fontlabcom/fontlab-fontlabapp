# this_file: src/fontlabapp/fontui/_tool_layouts.py
# SPDX-License-Identifier: Apache-2.0
"""The Fly layout of the single tool windows: component graph, find files,
images and text reports.

What: each function takes a finished window and moves its controls into one Fly
page. The window classes stay as they are, because other apps embed them in
their own tabs; only the windows that the scripts open get this layout.
Used through ``hosting.show_hosted``.
"""

from typing import Any

from PythonQt import QtGui

from ..qt.help import set_help
from .fly import ABOUT_TEXT
from .hosting import host_fly

_CREDITS = {
    "graph": "After the Elastic Nodes example of Qt and PyQt (Riverbank Computing, Nokia).",
    "files": "After the Find Files example of Qt and PyQt (Riverbank Computing, Nokia).",
    "image": "After the Image Viewer example of Qt and PyQt (Riverbank Computing, Nokia).",
    "svg_path_commands": "After Dump to SVG by Simon Cozens.",
    "utilities_magic_remover": "After Magic Remover by Reza Bohloul.",
    "category_xml": "After Categories to XML Lib Key by Simon Cozens.",
}


def _about(key: str) -> str:
    """The shared About text, with the origin of this tool first."""
    credit = _CREDITS.get(key)
    return f"{credit}\n{ABOUT_TEXT}" if credit else ABOUT_TEXT


def _tidy(window: Any, fly: Any) -> None:
    """Hide what the page does not use: notes, menus and a second Close button."""
    for child in window.children():
        if child.isWidgetType() and not child.isWindow() and child != fly.widget:
            child.hide()


def _speak(window: Any, fly: Any) -> None:
    from ..qt.properties import value

    old, window.status = window.status, fly.status
    fly.status.setText(value(old, "text"))
    set_help(old, "Status", "The status line of the window shows this text.")


def component_graph(window: Any) -> None:
    """The graph in the middle; its source and the list of references at the left."""
    fly = window.fly = host_fly(
        window, "Component Dependency Graph", about=_about("graph")
    )
    page = fly.add_page("Components")
    window.mode.setItemText(0, "Current font")
    window.mode.setItemText(1, "Sample of nine glyphs")
    page.add_row(
        page.inputs,
        "Graph",
        window.mode,
        "The components of the current master, or a small sample graph.",
        stretch=True,
    )
    window.report.setMaximumHeight(16777215)
    caption = QtGui.QLabel("References")
    caption.setBuddy(window.report)
    set_help(
        window.report,
        "References",
        "Each composite glyph and the glyph it uses. Isolated glyphs come last.",
        label=caption,
    )
    page.inputs.addWidget(caption)
    page.inputs.addWidget(window.report, 1)
    set_help(
        window.view,
        "Graph",
        "Drag a glyph to move it here; the font does not change. "
        "Hold the pointer over a glyph to see its name.",
    )
    page.process.addWidget(window.view, 1)
    for button, title, text in (
        (window.shuffle_button, "Shuffle", "Puts the glyphs in random places."),
        (window.stop_button, "Stop Motion", "Stops the movement of the graph."),
        (window.close_button, "Close", "Closes the window."),
        (window.refresh_button, "Refresh", "Reads the components of the font again."),
    ):
        set_help(button, title, text)
    fly.set_actions(
        page,
        more=[window.shuffle_button, window.stop_button, window.refresh_button],
        primary=window.refresh_button,
    )
    _speak(window, fly)
    _tidy(window, fly)


def find_files(window: Any) -> None:
    """What to find at the left, the files in the middle."""
    fly = window.fly = host_fly(window, "Find Files", about=_about("files"))
    page = fly.add_page("Files")
    for text, control, help in (
        ("Name", window.pattern, "A file name or a pattern such as *.vfj."),
        ("Text", window.containing, "List only the files that contain this text."),
        ("Folder", window.directory, "The folder to search, with its subfolders."),
    ):
        control.setMinimumContentsLength(12)
        page.add_row(page.inputs, text, control, help, stretch=True)
    set_help(window.browse_button, "Browse", "Chooses the folder to search.")
    page.inputs.addWidget(window.browse_button)
    page.inputs.addStretch(1)
    set_help(
        window.table, "Files", "The files that were found. Double-click one to open it."
    )
    page.process.addWidget(window.table, 1)
    set_help(window.find_button, "Find", "Lists the files that match.")
    set_help(window.cancel_button, "Cancel", "Stops the search.")
    fly.set_actions(page, more=[window.find_button], primary=window.find_button)
    _speak(window, fly)
    _tidy(window, fly)


def reference_image(window: Any) -> None:
    """The image with one row of zoom buttons below it; Open and Print in the bar."""
    main = window.inherits("QMainWindow")
    box = QtGui.QWidget(window) if main else window
    fly = window.fly = host_fly(
        box, "Reference Image", big=True, about=_about("image")
    )
    fly.on_close = window.close
    page = fly.add_page("Image")
    page.process.addWidget(window.scroll_area, 1)
    set_help(window.scroll_area, "Image", "The open image. Scroll to see other parts.")
    row = QtGui.QHBoxLayout()
    window.command_buttons = {}
    for key, title, text in (
        ("zoom_in", "Zoom In", "Shows the image 25% larger."),
        ("zoom_out", "Zoom Out", "Shows the image 20% smaller."),
        ("normal", "Actual Size", "Shows one image pixel as one screen point."),
        ("fit", "Fit to Window", "Fits the image to the window, or stops this."),
        ("print", "Print…", "Opens the print dialog for this image."),
        ("open", "Open…", "Chooses an image file."),
    ):
        button = _command(window, fly, key, title)
        set_help(button, title, text)
        if key not in ("print", "open"):
            row.addWidget(button)
    row.addStretch(1)
    page.process.addLayout(row)
    buttons = window.command_buttons
    fly.set_actions(
        page, more=[buttons["print"], buttons["open"]], primary=buttons["open"]
    )
    _speak(window, fly)
    if main:
        window.menuBar().hide()
        window.setCentralWidget(box)
    else:
        _tidy(window, fly)


def snapshot(window: Any) -> None:
    """A ``SnapshotTextDialog``: the text, a scope option above it, Refresh in the bar."""
    fly = window.fly = host_fly(window, "Report", about=_about(window.KEY))
    page = fly.add_page("Report")
    scope = getattr(window, "current_only", None)
    if scope is not None:
        page.process.addWidget(scope)
        window.output.setMinimumWidth(440)  # two result lines, without wrapping
        window.output.setMaximumHeight(90)
    window.output.setMinimumHeight(60)
    page.process.addWidget(window.output, 1)
    fly.set_actions(page, more=[window.refresh_button], primary=window.refresh_button)
    fly.big = scope is None  # the answer to a scope option is two lines long
    _speak(window, fly)
    _tidy(window, fly)
    set_help(fly.status, "Status", "The result of the last check.")
    for label in fly.about_box.findChildren(QtGui.QLabel):
        set_help(label, "About", "The source, authors and licence.")
    window.close_button = fly.close_button


def selection_panel(window: Any) -> None:
    """A ``SelectionPanel``: its controls and table; Use selection and the action in the bar.

    There is no preview area: the user selects in the Glyph window beside it.
    """
    from ..qt.properties import value

    fly = window.fly = host_fly(window, window.TITLE, about=_about(window.KEY))
    page = fly.add_page(window.TITLE)
    page.process.addLayout(_free(window.layout(), window.grid))
    window.table.horizontalHeader().setSectionResizeMode(
        0, QtGui.QHeaderView.ResizeToContents
    )
    window.table.setMinimumWidth(500)  # the reasons fit on one or two lines
    page.process.addWidget(window.table, 1)
    fly.set_actions(
        page,
        more=[window.selection_button, window.apply_button],
        primary=window.apply_button,
    )
    intro = value(window.subtitle, "text")
    _speak(window, fly)
    if not value(fly.status, "text"):
        fly.status.setText(intro)
    window.subtitle = fly.status  # one text: refusals and results
    set_help(
        fly.status,
        "Result",
        "What to select, how many rows are ready, or what the action changed.",
    )
    _tidy(window, fly)
    window.close_button = fly.close_button


def _free(root: Any, layout: Any) -> Any:
    """Take ``layout`` out of ``root``, so that another layout can own it."""
    root.removeItem(layout)
    layout.setParent(None)
    return layout


def _command(window: Any, fly: Any, key: str, title: str) -> Any:
    """A button for one menu command; it follows the state of the command."""
    from ..qt.properties import value

    action = window.commands[key]
    button = window.command_buttons[key] = QtGui.QPushButton(title, fly.widget)
    button.setCheckable(value(action, "isCheckable"))

    def follow(*args: Any) -> None:
        button.setEnabled(value(action, "isEnabled"))
        button.setChecked(value(action, "isChecked"))

    fly.connect(button.clicked, lambda *args: action.trigger())
    # The window owns the command, so the window also ends this connection.
    window.scope.connect(action.changed, follow)
    window.addAction(action)  # its shortcut works without the menu
    follow()
    return button
