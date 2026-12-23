# this_file: src/fontlabapp/fontui/_lab_layouts.py
# SPDX-License-Identifier: Apache-2.0
"""Where the controls of the older editors go in the Fly layout.

What: each function takes a tool prepared by ``hosting.host_tool`` and moves the
controls of its editors into the areas of the page, the preview and the action
bar. The editors keep their own signals, checks and Undo names; only the place
of a control changes. What stays in the editor's own widget is hidden with it.
Used by the Font UI Lab tools that write or stage edits.
"""

import re
from typing import Any

from PythonQt import QtGui

from ..qt.help import set_help
from .hosting import GlyphPane, add_preview, add_sequence, choose_current


def name_window(tool: Any, dialog: Any, title: str, label: str) -> None:
    """The font a tool works on is part of its window title."""
    label = re.sub(r"\.(vf[cj]|ufoz?|glyphs)$", "", label or "")
    dialog.setWindowTitle(f"{title} — {label}" if label else title)
    tool.target.hide()


def _say_in_bar(tool: Any, editor: Any) -> None:
    """The editor reports in the action bar, the one status line of the window."""
    old, editor.diagnostic = editor.diagnostic, tool.fly.status
    if str(_text(old)):
        tool.fly.status.setText(str(_text(old)))
    old.hide()


class _TabStatus:
    """The status of one tab: ``setText`` shows it only while its tab is open."""

    def __init__(self, tool: Any, page: Any, old: Any) -> None:
        self.fly, self.page, self.text = tool.fly, page, str(_text(old))
        old.hide()

    def setText(self, text: str) -> None:
        self.text = text
        self.show()

    def show(self) -> None:
        tabs = self.fly.tabs
        if tabs.indexOf(self.page.widget) == _index(tabs):
            self.fly.status.setText(self.text)


def _value(control: Any, name: str) -> Any:
    from ..qt.properties import value

    return value(control, name)


def _text(label: Any) -> Any:
    return _value(label, "text")


def _button(button: Any, text: str, help: str) -> Any:
    button.setText(text)
    set_help(button, text, help)
    return button


def _list(area: Any, title: str, control: Any, help: str, stretch: int = 1) -> None:
    caption = QtGui.QLabel(title)
    caption.setBuddy(control)
    set_help(control, title, help, label=caption)
    area.addWidget(caption)
    area.addWidget(control, stretch)


def _kerning_controls(tool: Any, page: Any, editor: Any) -> None:
    """Pairs at the left, the edited pair in the middle, the writes in the bar."""
    set_help(
        editor.filter_control,
        "Filter pairs",
        "Type a part of a glyph or class name to list only the pairs that contain it.",
    )
    page.inputs.addWidget(editor.filter_control)
    _list(
        page.inputs,
        "Pairs",
        editor.pair_list,
        "The kerning pairs of the current master: left, right and value. "
        "Click a pair to edit it.",
    )
    for text, control, help in (
        ("Left", editor.left_control, "A glyph name or the name of a left kerning class."),
        (
            "Right",
            editor.right_control,
            "A glyph name or the name of a right kerning class.",
        ),
    ):
        page.add_row(page.process, text, control, help, stretch=True)
    editor.value_control.setMaximumWidth(80)
    page.process_row(
        "Kerning", editor.value_control, "The kerning value in font units."
    )
    page.process.addStretch(1)
    more = [
        _button(
            editor.delete_button,
            "Delete Pair",
            "Removes the pair on show from the kerning of the current master.",
        ),
        _button(
            editor.reload_button,
            "Reload",
            "Reads the kerning from the font again and drops what you typed.",
        ),
        _button(
            editor.apply_button,
            "Apply Pair",
            "Writes the value to the kerning of the current master. "
            "A kerning class changes all pairs with its glyphs.",
        ),
    ]
    tool.fly.set_actions(page, more=more, primary=editor.apply_button)
    editor.widget.hide()


def kerning(tool: Any, editor: Any) -> None:
    """Kerning Proof Workbench."""
    add_sequence(tool, editor.preview)
    _kerning_controls(tool, tool.page, editor)
    _say_in_bar(tool, editor)


def kerning_groups(tool: Any) -> None:
    """Kerning Group Explorer: one tab for the classes, one for the pairs."""
    groups, editor, page = tool.groups, tool.kerning, tool.page
    _list(page.inputs, "Groups", groups.group_list, "Click a group to see its glyphs.", 2)
    _list(
        page.inputs,
        "Members",
        groups.member_list,
        "The glyphs of the group. Click one to see it; select some to remove them.",
        2,
    )
    page.add_row(
        page.process,
        "Group name",
        groups.name_control,
        "The name for a new group, or the new name of the selected group.",
        stretch=True,
    )
    row = QtGui.QHBoxLayout()
    for key, text, help in (
        ("add", "Add Group", "Makes an empty group with the name in the field."),
        ("rename", "Rename", "Gives the selected group the name in the field."),
        ("delete", "Delete Group", "Removes the selected group from the font."),
    ):
        row.addWidget(_button(groups.buttons[key], text, help))
    row.addStretch(1)
    page.process.addLayout(row)
    page.add_row(
        page.process,
        "Glyphs to add",
        groups.members_control,
        "Glyph names with spaces between them.",
        stretch=True,
    )
    page.inputs.addWidget(
        _button(
            groups.buttons["remove_members"],
            "Remove Selected",
            "Takes the glyphs that are selected in the Members list out of the group.",
        )
    )
    add = _button(
        groups.buttons["add_members"],
        "Add Glyphs",
        "Adds the glyphs in the field to the group.",
    )
    page.process.addStretch(1)
    for button, side in ((tool.use_left, "left"), (tool.use_right, "right")):
        _button(
            button,
            f"Use as {side.title()}",
            f"Puts the selected group in the {side} field of the Pairs tab.",
        )
    _button(
        groups.reload_button,
        "Reload",
        "Reads the groups from the font again and drops what you typed.",
    )
    tool.fly.set_actions(
        page,
        more=[tool.use_left, tool.use_right, groups.reload_button, add],
        primary=add,
    )
    pairs = tool.fly.add_page("Pairs")
    _kerning_controls(tool, pairs, editor)
    add_sequence(tool, editor.preview)
    groups.preview.close()  # the shared preview takes its place
    groups.preview = GlyphPane(tool.font, None, tool.fly.preview_box)
    tool.fly.preview_layout.insertWidget(0, groups.preview.widget, 1)
    groups.widget.hide()
    groups.diagnostic = _TabStatus(tool, page, groups.diagnostic)
    editor.diagnostic = _TabStatus(tool, pairs, editor.diagnostic)
    tool.diagnostic.hide()
    tool.diagnostic = tool.fly.status

    def shown(*args: Any) -> None:
        first = tool.fly.tabs.indexOf(page.widget) == _index(tool.fly.tabs)
        groups.preview.widget.setVisible(first)
        editor.preview.widget.setVisible(not first)
        groups.diagnostic.show()
        editor.diagnostic.show()

    tool.fly.connect(tool.fly.tabs.currentChanged, shown)
    shown()


def _index(tabs: Any) -> int:
    from ..qt.properties import value

    return value(tabs, "currentIndex")


def features(tool: Any) -> None:
    """Feature Source and Proof."""
    editor, page = tool.editor, tool.page
    add_sequence(tool, tool.proof)
    row = QtGui.QHBoxLayout()
    caption = QtGui.QLabel("Block")
    caption.setBuddy(editor.block_control)
    set_help(
        editor.block_control,
        "Block",
        "The part of the feature code to edit: the prefix, the classes or one feature.",
        label=caption,
    )
    set_help(
        editor.tag_control, "New feature", "The four-letter tag of a feature to add."
    )
    _button(editor.add_button, "Add Feature", "Adds an empty feature with this tag.")
    _button(
        editor.remove_button, "Remove Feature", "Removes the feature that is on show."
    )
    editor.tag_control.setMaximumWidth(110)
    for control in (
        caption,
        editor.block_control,
        editor.tag_control,
        editor.add_button,
        editor.remove_button,
    ):
        row.addWidget(control)
    row.addStretch(1)
    row.addWidget(editor.status)
    page.process.addLayout(row)
    set_help(
        editor.text_control,
        "Feature code",
        "The code as it is stored in the font. This tool does not compile it, "
        "so the preview shows kerning but no OpenType features.",
    )
    page.process.addWidget(editor.text_control, 1)
    _button(
        editor.revert_button,
        "Revert",
        "Drops your edits and shows the feature code of the font.",
    )
    _button(
        editor.apply_button,
        "Apply Changes",
        "Writes your edits to the font. If the code changed in FontLab since you "
        "started, your version replaces it.",
    )
    tool.fly.set_actions(
        page,
        refresh=tool.refresh_proof,
        more=[editor.revert_button, editor.apply_button],
        primary=editor.apply_button,
    )
    tool.refresh_button = tool.fly.refresh_button
    editor.widget.hide()
    _say_in_bar(tool, editor)


def _matrix(page: Any, editor: Any) -> None:
    """The numbers of an affine transformation in two short rows."""
    for name in ("glyph_control", "method_control"):  # hidden: the tool has one glyph
        control = getattr(editor, name, None)
        if control is not None:
            set_help(control, name.split("_")[0].title(), "Not used by this tool.")
    grid = QtGui.QGridLayout()
    names = {
        "xx": ("Scale x", "The horizontal scale; 1 keeps the width."),
        "xy": ("Shear y", "How far a point moves up for each unit to the right."),
        "yx": ("Shear x", "How far a point moves right for each unit up. 0.2 slants."),
        "yy": ("Scale y", "The vertical scale; 1 keeps the height."),
        "dx": ("Move x", "How far everything moves to the right, in font units."),
        "dy": ("Move y", "How far everything moves up, in font units."),
    }
    for number, key in enumerate(("xx", "yx", "dx", "yy", "xy", "dy")):
        text, help = names[key]
        control = editor.matrix[key]
        control.setMaximumWidth(80)
        caption = QtGui.QLabel(text)
        caption.setBuddy(control)
        set_help(control, text, help, label=caption)
        line, column = divmod(number, 3)
        grid.addWidget(caption, line, 2 * column)
        grid.addWidget(control, line, 2 * column + 1)
    grid.setColumnStretch(6, 1)
    page.process.addLayout(grid)
    row = QtGui.QHBoxLayout()
    caption = QtGui.QLabel("Intensity")
    caption.setBuddy(editor.intensity_slider)
    help = "How much of the transformation is used, in percent."
    set_help(editor.intensity_slider, "Intensity", help, label=caption)
    set_help(editor.intensity_field, "Intensity", help)
    set_help(
        editor.enabled_control, "Enabled", "Turn off to use the original outlines."
    )
    editor.enabled_control.setText("Enabled")
    editor.intensity_field.setMaximumWidth(60)
    _button(editor.buttons["reset"], "Reset", "Returns to the original outlines.")
    row.addWidget(caption)
    row.addWidget(editor.intensity_slider, 1)
    for control in (
        editor.intensity_field,
        editor.enabled_control,
        editor.buttons["reset"],
    ):
        row.addWidget(control)
    page.process.addLayout(row)


def batch(tool: Any) -> None:
    """Batch UFO Recipe Workbench: files at the left, the recipe and the log beside them."""
    editor, panel, page = tool.editor, tool.panel, tool.page
    for control in (
        editor.compare_control,
        editor.script_view,
        *(button for key, button in editor.buttons.items() if key != "reset"),
    ):
        set_help(control, "Preview tools", "Not used by this tool: it shows no glyph.")
    _list(
        page.inputs,
        "Source UFOs",
        panel.source_list,
        "The UFO folders to transform. They are read only.",
    )
    page.inputs.addWidget(
        _button(panel.add_button, "Add Sources…", "Chooses UFO folders to transform.")
    )
    _matrix(page, editor)
    page.add_row(
        page.process,
        "Destination folder",
        panel.destination_control,
        "The new UFOs go here. A file that exists is never replaced.",
        stretch=True,
    )
    _list(page.process, "Finished UFOs", panel.log, "One line for each finished UFO.")
    _button(
        panel.cancel_button,
        "Stop",
        "Stops before the next UFO. The UFOs that are ready stay.",
    )
    _button(
        panel.start_button,
        "Start Batch",
        "Writes a transformed copy of each source UFO into the destination folder.",
    )
    tool.fly.set_actions(
        page,
        more=[panel.cancel_button, panel.start_button],
        primary=panel.start_button,
    )
    if hasattr(panel, "status"):
        old, panel.status = panel.status, tool.fly.status
        tool.fly.status.setText(str(_text(old)))
        old.hide()
    editor.widget.hide()
    panel.widget.hide()


def detached(tool: Any) -> None:
    """Detached Transform Preview before a capture: the layer and glyph to copy."""
    page = tool.page
    page.add_row(
        page.inputs, "Layer", tool.layer_control, "The layer to copy.", stretch=True
    )
    page.add_row(
        page.inputs, "Glyph", tool.glyph_control, "The glyph to copy.", stretch=True
    )
    page.inputs.addStretch(1)
    _button(
        tool.capture_button,
        "Capture",
        "Copies the glyph for an experiment. The font never changes.",
    )
    tool.fly.set_actions(page, more=[tool.capture_button], primary=tool.capture_button)
    tool.note.hide()


def detached_stage(tool: Any, stage: Any) -> None:
    """The captured glyph: the drawing at the top, the numbers and both proofs below."""
    editor = stage.editor
    page = tool.page
    host = stage.host = QtGui.QWidget(page.widget)
    layout = QtGui.QVBoxLayout(host)
    layout.setContentsMargins(0, 0, 0, 0)

    class Area:  # the same calls as a page, for one stage only
        process = layout

    _matrix(Area, editor)
    row = QtGui.QHBoxLayout()
    for key, text, help in (
        ("view", "Reset View", "Fits the glyph in the drawing."),
        ("zoom", "Zoom In", "Makes the drawing larger."),
        ("script", "Show Script", "Shows the Python code that makes this change."),
        ("save", "Save Settings…", "Saves the numbers as a new JSON file."),
        ("load", "Load Settings…", "Reads the numbers from a JSON file."),
    ):
        row.addWidget(_button(editor.buttons[key], text, help))
    set_help(
        editor.compare_control,
        "Compare with original",
        "Draws the original outline over the result.",
    )
    row.insertWidget(0, editor.compare_control)
    row.addStretch(1)
    layout.addLayout(row)
    set_help(editor.script_view, "Script", "The Python code that makes this change.")
    layout.addWidget(editor.script_view, 1)
    pair = QtGui.QHBoxLayout()
    for title, peer in (("Before", stage.before), ("After", stage.after)):
        column = QtGui.QVBoxLayout()
        column.addWidget(QtGui.QLabel(title))
        peer.scroll.setFrameShape(QtGui.QFrame.NoFrame)
        peer.scroll.setBackgroundRole(QtGui.QPalette.Base)  # as the canvas in it
        column.addWidget(peer.scroll, 1)
        pair.addLayout(column)
        peer.widget.hide()
    layout.addLayout(pair, 1)
    page.process.addWidget(host, 1)
    tool.fly.preview_layout.insertWidget(0, editor.canvas, 1)
    editor.canvas.setMinimumSize(200, 120)
    _say_in_bar(tool, editor)
    editor.widget.hide()


def drop_stage(stage: Any) -> None:
    """Hide the controls of a stage that a newer capture replaces.

    They are deleted with the window: their owners still have to disconnect them.
    """
    host = getattr(stage, "host", None)
    if host is not None:
        host.hide()
        stage.editor.canvas.hide()


def _status(tool: Any) -> None:
    """The status label of the tool becomes the one of the action bar."""
    old, tool.status = tool.status, tool.fly.status
    tool.fly.status.setText(str(_text(old)))


def _refresh(tool: Any, page: Any, help: str, *more: Any) -> None:
    """The Refresh button of the tool is the blue button; ``more`` go before it."""
    button = _button(tool.refresh_button, "Refresh", help)
    tool.fly.set_actions(page, more=[*more, button], primary=button)


def _current_glyph(font: Any) -> str:
    """The glyph selected in the Font window, if ``font`` is the current font, else ""."""
    from fontlabapp.core.scripting import current_package

    from .fly_page import selected_names
    from .hinting import package_of

    package = package_of(font)
    current = None if package is None else current_package()
    if current is None or package.id != current.id:
        return ""
    return next(iter(selected_names()), "")


def interpolation(tool: Any, page: Any) -> None:
    """Interpolation Preview: glyph and masters at the left, the axes in the middle."""
    for text, control, help in (
        ("Glyph", tool.glyph, "The name of the glyph to interpolate."),
        ("First", tool.first, "The first source master. Its outline is dashed."),
        ("Second", tool.second, "The second source master. Its outline is dashed."),
    ):
        page.add_row(page.inputs, text, control, help, stretch=True)
    page.inputs.addStretch(1)
    add_preview(tool.fly, tool.view)
    controls = tool.controls
    if controls is not None:
        page.process.addWidget(controls.widget, 1)
        for kind in (QtGui.QSlider, QtGui.QDoubleSpinBox):
            for control in controls.widget.findChildren(kind):
                name = str(_value(control, "accessibleName")) or "Axis"
                set_help(
                    control,
                    name,
                    "The position on this axis. The preview works only on the line "
                    "between the two chosen masters.",
                )
        _button(controls.reset_button, "Reset Axes", "Moves every axis to its default.")
        set_help(
            controls.location_list,
            "Sources and instances",
            "Click an entry to move the axes to its position.",
        )
    _refresh(
        tool,
        page,
        "Reads the stored outlines again. The preview mixes two masters in a straight "
        "line and never changes the font.",
    )
    _button(tool.close_button, "Close", "Closes the window.")
    _status(tool)
    if controls is not None and not str(_value(tool.glyph, "text")):
        name = _current_glyph(tool.font)
        if name:
            tool.glyph.setText(name)
            tool.refresh()


def sources(tool: Any, page: Any) -> None:
    """Designspace Source Comparison: what to compare at the left, the report beside it."""
    for text, control, help in (
        ("Reference", tool.left, "The source layer to compare with."),
        ("Compared", tool.right, "The source layer to check."),
        ("Glyph", tool.glyph, "The glyph to compare in both layers."),
    ):
        control.setMinimumContentsLength(12)
        page.add_row(page.inputs, text, control, help, stretch=True)
    page.inputs.addStretch(1)
    set_help(
        tool.report,
        "Comparison",
        "The advance widths, and the differences in contours, node types, anchors and "
        "components. A match does not prove that the glyph interpolates well.",
    )
    page.process.addWidget(tool.report, 1)
    pane = GlyphPane(tool.font, None, tool.fly.widget)
    add_preview(tool.fly, pane)

    def show_glyph(*args: Any) -> None:
        pane.set_glyph(str(_value(tool.glyph, "currentText")) or None)

    tool.fly.connect(tool.glyph.currentIndexChanged, show_glyph)
    row = tool.glyph.findText(_current_glyph(tool.font) or "")
    if row > 0:
        tool.glyph.setCurrentIndex(row)
    show_glyph()
    _button(
        tool.open_button,
        "Open Designspace…",
        "Chooses a .designspace file and reports on its sources instead.",
    )
    _refresh(tool, page, "Compares the two layers of the open font again.", tool.open_button)
    _status(tool)


def representations(tool: Any, page: Any) -> None:
    """Representation and Notification Explorer: glyphs left, the values beside them."""
    page.inputs.addWidget(tool.browser.widget, 1)
    add_preview(tool.fly, tool.browser.preview)
    set_help(
        tool.table,
        "Representations",
        "The cached area, and the bounds and outline read just now. Reading fills the "
        "cache. Only changes made by scripts are counted.",
    )
    tool.table.setColumnWidth(0, 160)
    tool.table.setColumnWidth(1, 260)
    page.process.addWidget(tool.table, 1)
    _refresh(tool, page, "Reads the glyph again. Unfinished edits stay.")
    _status(tool)
    choose_current(tool.browser)
