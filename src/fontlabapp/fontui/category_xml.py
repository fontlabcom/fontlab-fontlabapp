# this_file: src/fontlabapp/fontui/category_xml.py
# SPDX-License-Identifier: Apache-2.0
"""Owned category XML pane using the original complete font snapshot policy."""

from typing import Any


def category_report(shell: Any, classify: Any, tab: Any = None) -> Any:
    """Own the complete ordered category fragment and its refresh callback.

    ``tab`` is the window tab that shows the pane; the caller then binds the
    actions and reads on opening. Without it the pane binds and reads itself.
    """
    from PythonQt import QtGui
    from fontlabapp.features.categories import model
    from fontlabapp.fontui.lifecycle import Owned
    from fontlabapp.qt.help import set_help

    owner = tab
    tab = Owned(shell.widget)
    tab.output = QtGui.QPlainTextEdit(tab.widget)
    tab.output.setReadOnly(True)
    tab.output.setAccessibleName("Category XML")
    set_help(
        tab.output,
        "Category XML",
        "Select and copy the XML for all glyphs in font order, then add it to the lib.plist "
        "of a UFO. Marks become mark and all other glyphs become base. No file is written.",
    )
    tab.layout.addWidget(tab.output, 1)

    def say(text: str) -> None:
        if owner is None:
            shell.set_status(text)
        else:
            shell.set_status(text, owner)

    def refresh() -> None:
        tab.output.clear()
        try:
            if classify is None:
                raise ValueError(
                    "Category XML needs GlyphData; use the Scriptmix launcher."
                )
            shell.font_audit.package()
            report = model.capture(classify)
            shell.font_audit.package()
            tab.output.setPlaceholderText("")
            tab.output.setPlainText(model.render(report))
            say(f"{len(report.rows)} glyphs. No font or file changes.")
        except Exception as error:  # noqa: BLE001 - contain native capture and Qt callbacks
            tab.output.clear()
            tab.output.setPlaceholderText(str(error))
            say(str(error))

    tab.refresh = refresh
    if owner is None:
        shell.set_actions(tab, refresh=refresh)
        refresh()
    return tab
