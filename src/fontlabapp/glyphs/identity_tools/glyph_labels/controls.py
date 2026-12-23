# this_file: src/fontlabapp/glyphs/identity_tools/glyph_labels/controls.py
# SPDX-License-Identifier: Apache-2.0
"""Stage palette and tag choices before the shared shell's explicit Apply."""

from typing import Any

from fontlabapp.qt.help import set_help
from fontlabapp.qt.properties import value as qt_value


def disconnect(panel: Any, signals: tuple[Any, ...]) -> None:
    for signal, slot in list(panel._connections):
        if signal in signals:
            signal.disconnect(slot)
            panel._connections.remove((signal, slot))


def tags(parent: Any) -> Any:
    from PythonQt import QtGui

    from .glyph_tags import _dialog_type

    panel = _dialog_type()(parent)
    disconnect(
        panel,
        (
            panel.tag.returnPressed,
            panel.add_button.clicked,
            panel.remove_button.clicked,
        ),
    )
    panel.operation = QtGui.QComboBox(panel)
    panel.operation.addItems(["Add tag", "Remove ticked tags"])
    panel.tag_row.insertWidget(0, panel.operation)
    set_help(
        panel.operation,
        "Tag action",
        "Add one tag to all editable glyphs in the selection, or remove the tags ticked below. A tag already on a glyph is never added twice.",
    )

    def apply() -> None:
        index = qt_value(panel.operation, "currentIndex")
        return panel.add_tag() if index == 0 else panel.remove_ticked()

    panel.apply_staged = apply
    return panel


def marks(parent: Any) -> Any:
    from .mark_color_palette import PRESETS, _dialog_type

    panel = _dialog_type()(parent)
    colours = {mark: label for label, mark in PRESETS}
    disconnect(panel, tuple(button.clicked for button in panel.swatches.values()))
    panel.mark = None  # the chosen swatch; None until the user picks one

    def stage(mark: int) -> None:
        panel.mark = mark
        for value, button in panel.swatches.items():
            button.setChecked(value == mark)
        panel.status.setText(
            f"{colours[mark]} selected. Preview the change before applying it."
        )

    for value, button in panel.swatches.items():
        button.setCheckable(True)  # the host compares it before Apply
        label = colours[value]
        action = (
            f"Chooses {label.lower()} for" if value else "Chooses to clear marks from"
        )
        set_help(
            button,
            label,
            f"{action} the listed glyphs. Counts show the whole font first, then the editable selection. Preview before applying the change.",
        )
        panel._connect(button.clicked, lambda *args, value=value: stage(value))

    def apply() -> None:
        if panel.mark is None:
            raise ValueError("Choose a mark colour first.")
        return panel.apply(panel.mark)

    panel.apply_staged = apply
    return panel
