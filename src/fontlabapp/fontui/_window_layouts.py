# this_file: src/fontlabapp/fontui/_window_layouts.py
# SPDX-License-Identifier: Apache-2.0
"""The Fly layout of the last single windows: font info, UFO round trip, glyph
editor, character map, sidebearing marker, layer copy and text holder.

What: each function takes a finished window and moves its controls into one Fly
page. The window classes stay as they are, because labs and studios embed them;
only the windows that the scripts open get this layout. The controls keep their
signals, checks and Undo names.
Used through ``hosting.show_owned`` and ``hosting.show_hosted``.
"""

from typing import Any

from PythonQt import QtCore, QtGui

from ..qt.help import set_help
from ..qt.properties import value
from ._lab_layouts import _button, _list, _say_in_bar
from ._tool_layouts import _speak, _tidy
from .fly import ABOUT_TEXT
from .hosting import add_preview, host_fly, show_view

#: Caption and help of each field of the font information.
_INFO = {
    "familyName": ("Family name", "The name of the font family."),
    "styleName": ("Style name", "The name of this style, such as Bold Italic."),
    "unitsPerEm": ("Units per em", "The size of the em square, a whole number."),
    "ascender": ("Ascender", "The height of the ascenders, in font units."),
    "descender": ("Descender", "The depth of the descenders, usually negative."),
    "capHeight": ("Cap height", "The height of flat capital letters, in font units."),
    "xHeight": ("x-height", "The height of flat lowercase letters, in font units."),
    "italicAngle": ("Italic angle", "In degrees. A slant to the right is negative."),
    "versionMajor": ("Major version", "The version number before the point."),
    "versionMinor": ("Minor version", "The version number after the point."),
    "note": ("Note", "Your own note about the font."),
    "copyright": ("Copyright", "The copyright notice."),
    "trademark": ("Trademark", "The trademark notice."),
    "openTypeNameDesigner": ("Designer", "Who designed the font."),
    "openTypeNameDesignerURL": ("Designer URL", "The website of the designer."),
    "openTypeNameManufacturer": ("Manufacturer", "The company that makes the font."),
    "openTypeNameManufacturerURL": ("Manufacturer URL", "The website of the maker."),
    "openTypeNameLicense": ("License", "What users may do with the font."),
    "openTypeNameLicenseURL": ("License URL", "Where the full license is."),
    "openTypeOS2WeightClass": (
        "Weight class",
        "The OS/2 weight, 1 to 1000; Regular is 400. Belongs to the key master.",
    ),
    "openTypeOS2WidthClass": (
        "Width class",
        "The OS/2 width, 1 to 9; Normal is 5. Belongs to the key master.",
    ),
    "openTypeOS2Panose": (
        "PANOSE",
        "Ten whole numbers with spaces between them. Belongs to the key master.",
    ),
    "postscriptStemSnapH": (
        "Horizontal stems",
        "Stem widths with spaces between them. Belongs to the key master.",
    ),
    "postscriptStemSnapV": (
        "Vertical stems",
        "Stem widths with spaces between them. Belongs to the key master.",
    ),
}
_SHORT = (
    "unitsPerEm",
    "ascender",
    "descender",
    "capHeight",
    "xHeight",
    "italicAngle",
    "versionMajor",
    "versionMinor",
    "openTypeOS2WeightClass",
    "openTypeOS2WidthClass",
)


def font_info(owner: Any, page: Any) -> None:
    """Font Info and Vertical Metrics: the form, with the report beside it."""
    for name, (title, help) in _INFO.items():
        field, caption = owner.fields[name], owner.captions[name]
        caption.setText(title)
        set_help(field, title, help, label=caption)
        if name in _SHORT:
            field.setMaximumWidth(80)
    row = QtGui.QHBoxLayout()
    owner.scroll.setFrameShape(QtGui.QFrame.NoFrame)
    row.addWidget(owner.scroll, 3)
    side = QtGui.QVBoxLayout()
    _list(
        side,
        "Vertical metrics",
        owner.report_view,
        "The OS/2, hhea and Windows heights that the font has now. "
        "Your unfinished edits are not in it.",
    )
    row.addLayout(side, 2)
    page.process.addLayout(row, 1)
    owner.fly.set_actions(
        page,
        more=[
            _button(
                owner.refresh_report_button,
                "Refresh Report",
                "Reads the vertical metrics of the font again. Your edits stay.",
            ),
            _button(
                owner.revert_button,
                "Revert",
                "Drops your edits and shows the values of the font.",
            ),
            _button(
                owner.apply_button,
                "Apply",
                "Writes all edited fields to the font as one step.",
            ),
        ],
        primary=owner.apply_button,
    )
    _say_in_bar(owner, owner)


def roundtrip(owner: Any, page: Any) -> None:
    """UFO Roundtrip Inspector: the report, with Inspect in the bar."""
    set_help(
        owner.text,
        "Report",
        "Every difference between the font, its exported UFO and the UFO read back.",
    )
    owner.text.setPlaceholderText("Click Inspect to see what a UFO export keeps and loses.")
    page.process.addWidget(owner.text, 1)
    _button(
        owner.inspect_button,
        "Inspect",
        "Exports the font to a temporary UFO, reads it back and lists the differences. "
        "The font does not change. A large font takes a while.",
    )
    owner.fly.set_actions(page, more=[owner.inspect_button], primary=owner.inspect_button)
    _speak(owner, owner.fly)


def glyph_editor(owner: Any, page: Any) -> None:
    """TGlyph: the glyph fills the window; which glyph and layer in one row below."""
    show_view(owner.fly, owner)
    set_help(
        owner.canvas,
        "Glyph",
        "Click or drag to select points, drag them to move them. Arrows move by 1, with "
        "Shift by 10. Delete removes points, O switches curve points. P is the pen: click "
        "to add points, click the first one to close. V selects again. "
        "Plus, minus and the wheel zoom; Space and drag moves the view.",
    )
    row = QtGui.QHBoxLayout()
    for text, control, use in (
        ("Glyph", owner.name_control, "Type a glyph name and press Return."),
        ("Layer", owner.layer_control, "The layer that you see and edit."),
    ):
        caption = QtGui.QLabel(text)
        caption.setBuddy(control)
        set_help(control, text, use, caption)
        row.addWidget(caption)
        row.addWidget(control)
        if control is owner.name_control:
            row.addWidget(owner.prev_control)
            row.addWidget(owner.next_control)
    owner.name_control.setMaximumWidth(180)
    owner.prev_control.setText("Previous")
    owner.follow_control.setText("Follow FontLab")
    row.addWidget(owner.fit_control)
    row.addWidget(owner.follow_control)
    row.addStretch(1)
    page.process.addLayout(row)
    owner.fly.set_actions(page, primary=None)


def character_map(window: Any) -> None:
    """Character Map: the text in your font, the reference font, and the characters."""
    main = window.inherits("QMainWindow")
    box = QtGui.QWidget(window) if main else window
    view = _proof_view(window)
    fly = window.fly = host_fly(box, "Character Map", None if view is None else "text", big=True)
    fly.on_close = window.close
    page = fly.add_page("Characters")
    set_help(
        window.text,
        "Text",
        "The characters you clicked, or any text that you type. The report and the "
        "preview show it in the current FontLab font.",
    )
    window.text.setPlaceholderText("Click characters or type")
    if view is None:
        page.process.addWidget(window.text)
    else:
        _show_proof(window, view)
    for text, control, help in (
        ("Font", window.family, "The installed font that draws the characters below."),
        ("Style", window.style_control, "The style of the reference font."),
        ("Size", window.size_control, "The size of the characters in the grid, in points."),
    ):
        page.add_row(page.inputs, text, control, help, stretch=control is window.family)
    window.family.setMinimumContentsLength(10)
    set_help(
        window.merging,
        "Font merging",
        "Lets the system draw characters that the reference font lacks in another font.",
    )
    page.inputs.addWidget(window.merging)
    _list(
        page.inputs,
        "In the FontLab font",
        window.output,
        "For each character of the text: its Unicode value and the glyphs that have it.",
    )
    window.output.setMaximumHeight(16777215)
    set_help(
        window.scroll_area,
        "Characters",
        "Click a character to add it to the text. A filled blue corner means that the "
        "FontLab font has it, a hollow one that it does not. Hold the pointer over it "
        "to see the glyph names.",
    )
    window.scroll_area.setAlignment(QtCore.Qt.AlignHCenter | QtCore.Qt.AlignTop)
    page.process.addWidget(window.scroll_area, 1)
    fly.set_actions(
        page,
        more=[
            _button(
                window.refresh_button, "Refresh", "Reads the Unicode values of the font again."
            ),
            _button(window.copy_button, "Copy Text", "Copies the text to the clipboard."),
        ],
        primary=window.copy_button,
    )
    set_help(window.close_button, "Close", "Closes the window.")
    _speak(window, fly)
    if main:
        window.setCentralWidget(box)
    else:
        _tidy(window, fly)


def _proof_view(window: Any) -> Any:
    """A text preview of the current font, or None without a font or Fontport."""
    from . import current_font
    from .ttext import TText

    try:
        font = current_font()
    except Exception:  # noqa: BLE001 - the map also works without its preview
        font = None
    if font is None:
        return None
    view = TText(font, window, text="")
    view.empty_hint = "Click characters to see them in your font."
    return view


def _show_proof(window: Any, view: Any) -> None:
    """The text of the window drives the preview; its field is the one below the preview."""
    from . import current_font

    fly = window.fly
    add_preview(fly, view)
    unused = QtGui.QWidget(fly.bar.widget)  # the bar shows its field again and again
    unused.hide()
    fly.bar.field.setParent(unused)
    fly.bar.row.insertWidget(0, window.text, 1)

    def show(*args: Any) -> None:
        text = str(value(window.text, "text"))
        view.set_text(text.replace("/", "//"))  # a slash would start a glyph name

    def follow(*args: Any) -> None:  # after Refresh another font can be the current one
        font = current_font()
        if font is not None:
            view.set_font(font)
            view.refresh()

    fly.connect(window.text.textChanged, show)
    fly.connect(window.refresh_button.clicked, follow)


def sidebearing_marker(window: Any) -> None:
    """Sidebearing Direction Marker: two controls. The Glyph window shows the result."""
    window.setMinimumWidth(0)
    window.setWindowTitle("Sidebearing Direction Marker")
    fly = window.fly = host_fly(window, "Sidebearing Direction Marker", big=False)
    page = fly.add_page("Marker")
    window.enabled_box.setText("Show the marker in the Glyph window")
    set_help(
        window.enabled_box,
        "Show the marker",
        "Draws a line and a triangle at the advance edge of each glyph in the Glyph "
        "window. The font does not change. Open this window again after you change the "
        "font, the master or the Glyph window.",
    )
    page.process.addWidget(window.enabled_box)
    page.process_row(
        "Direction",
        window.direction,
        "The writing direction of the text: it chooses the right or the left edge.",
    )
    page.process.addStretch(1)
    set_help(window.close_button, "Close", "Removes the marker and closes the window.")
    fly.set_actions(page, primary=None)
    _speak(window, fly)
    _tidy(window, fly)


def copy_layers(window: Any) -> None:
    """Copy Layers From Font: glyphs and source at the left, layers and plan beside them."""
    fly = window.fly = host_fly(window, "Copy Layers From Font", "glyph")
    page = fly.add_page("Copy")
    page.add_row(
        page.inputs,
        "Source font",
        window.source_picker,
        "The open font to copy from. It must have the same units per em.",
        stretch=True,
    )
    window.source_picker.setMinimumContentsLength(10)
    selection, add, preview, copy = window.action_buttons
    names = QtGui.QListWidget(page.widget)
    names.setUniformItemSizes(True)
    _list(
        page.inputs,
        "Glyphs to change",
        names,
        "The glyphs selected in the Font window. Click one to see it in the preview.",
    )
    page.inputs.addWidget(
        _button(
            selection,
            "Use font selection",
            "Reads the glyphs selected in the Font window and the list of open fonts again.",
        )
    )
    row = QtGui.QHBoxLayout()
    for text, control, help in (
        (
            "If the layer exists",
            window.mode_picker,
            (
                "Overwrite it, give the new or the old layer a suffix, or put the "
                "outlines into its mask."
            ),
        ),
        ("Suffix", window.suffix_field, "Added to the layer name in the two suffix modes."),
    ):
        caption = QtGui.QLabel(text)
        caption.setBuddy(control)
        set_help(control, text, help, label=caption)
        row.addWidget(caption)
        row.addWidget(control)
    window.suffix_field.setMaximumWidth(80)
    row.addStretch(1)
    row.addWidget(_button(add, "Add Layer", "Adds a row for another pair of layer names."))
    page.process.addLayout(row)
    set_help(
        window.mapping_table,
        "Layers",
        "Each row copies one source layer to one destination layer. "
        "Double-click a name to change it.",
    )
    window.mapping_table.horizontalHeader().setSectionResizeMode(QtGui.QHeaderView.Stretch)
    page.process.addWidget(window.mapping_table, 1)
    window.preview_field.setPlaceholderText("Click Preview to see what will be copied.")
    set_help(
        window.preview_field,
        "Plan",
        "One line for each glyph and layer: copied, or kept with the reason.",
    )
    page.process.addWidget(window.preview_field, 2)
    set_help(
        window.confirm_box,
        "Confirm",
        "Copy works only while this is on. Any change of the settings turns it off.",
    )
    page.process.addWidget(window.confirm_box)
    fly.set_actions(
        page,
        more=[
            _button(preview, "Preview", "Lists what would be copied. The fonts stay as they are."),
            _button(copy, "Copy", "Writes the previewed layers to the font as one Undo step."),
        ],
        primary=copy,
    )
    _speak(window, fly)
    _tidy(window, fly)
    _show_target(window, names, selection)


def _show_target(window: Any, names: Any, selection: Any) -> None:
    """The list and the preview follow the glyphs that the window read; never the plan."""
    from . import current_font
    from .hosting import GlyphPane

    fly = window.fly
    view = add_preview(fly, GlyphPane(None, None, fly.preview_box))

    def fill(*args: Any) -> None:
        view.font = current_font()
        blocked = names.blockSignals(True)
        names.clear()
        names.addItems(list(window.names))
        names.blockSignals(blocked)
        if window.names:
            names.setCurrentRow(0)
        else:
            view.set_glyph(None)

    fly.connect(names.currentTextChanged, lambda name: view.set_glyph(str(name) or None))
    fly.connect(selection.clicked, fill)  # after the window read the selection
    fill()


def text_holder(window: Any) -> None:
    """Text Holder: the text, one row to find and replace, and the three ways to end."""
    fly = window.fly = host_fly(
        window,
        "Text Holder",
        big=False,
        about="After Text Holder by Reza Bohloul.\n" + ABOUT_TEXT,
    )
    page = fly.add_page("Text")
    set_help(window.editor, "Text", "Your text. FontLab keeps it until you change it here.")
    window.editor.setPlaceholderText("Keep proof text here")
    page.process.addWidget(window.editor, 1)
    row = QtGui.QHBoxLayout()
    for field, button, title, text in (
        (window.find_input, window.find_button, "Find", "Selects the first match in the text."),
        (
            window.replace_input,
            window.replace_button,
            "Replace",
            "Replaces every match in the selection, or in the whole text.",
        ),
    ):
        set_help(field, title, "Capitals and lowercase letters are different.")
        set_help(button, title, text)
        row.addWidget(field, 1)
        row.addWidget(button)
    window.replace_button.setText("Replace")
    page.process.addLayout(row)
    set_help(window.save_button, "Save", "Saves the text. The window stays open.")
    set_help(window.save_close_button, "Save & Close", "Saves the text and closes the window.")
    set_help(window.ignore_button, "Ignore & Close", "The bar has this button.")
    fly.close_button.setText("Ignore && Close")
    set_help(
        fly.close_button,
        "Ignore & Close",
        "Closes the window. Changes since the last Save are lost.",
    )
    # No blue button: Return in the Find field would press it.
    fly.set_actions(page, more=[window.save_button, window.save_close_button], primary=None)
    _speak(window, fly)
    _tidy(window, fly)
