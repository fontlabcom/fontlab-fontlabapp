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
    from PythonQt import QtGui

    from .mark_color_palette import PRESETS, _dialog_type

    panel = _dialog_type()(parent)
    colours = {mark: label for label, mark in PRESETS}
    panel.mark_choice = QtGui.QComboBox(panel)
    panel.mark_choice.addItems(
        ["Choose a mark"] + [colours[mark] for mark in panel.swatches]
    )
    panel.root.insertWidget(0, panel.mark_choice)
    set_help(
        panel.mark_choice,
        "Mark colour",
        "Choose a colour for the listed glyphs, or None to clear their marks. The swatches below make the same choice.",
    )
    disconnect(panel, tuple(button.clicked for button in panel.swatches.values()))

    def stage(value: int) -> None:
        panel.mark_choice.setCurrentIndex(list(panel.swatches).index(value) + 1)
        panel.status.setText(
            f"{colours[value]} selected. Preview the change before applying it."
        )

    for value, button in panel.swatches.items():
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
        index = qt_value(panel.mark_choice, "currentIndex")
        if index == 0:
            raise ValueError("Choose a mark colour first.")
        return panel.apply(list(panel.swatches)[index - 1])

    panel.apply_staged = apply
    return panel
