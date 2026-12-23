# this_file: tests/_studio_pages.py
"""Work a studio tab whose Preview and Apply are in the shared action bar."""

def press(t, text):
    """Press ``text`` as the user does: the tab is in front, its operation is chosen.

    "Preview X" and the name of an operation stand for the shared Preview and
    Apply buttons of the bar. A disabled button does nothing.
    """
    from PySide6.QtWidgets import QPushButton

    shell = t.studio.shell
    shell.tabs.setCurrentWidget(t.widget)
    bar = {"Preview": shell.preview_button, "Apply": shell.apply_button}
    for index, operation in enumerate(t.operations):
        if text in (f"Preview {operation.subject}", operation.label):
            if len(t.operations) > 1:
                t.operation_box.setCurrentIndex(index)
            assert shell.apply_button.text() == operation.label
            text = "Apply" if text == operation.label else "Preview"
            break
    if text in bar:
        bar[text].click()
        return
    (button,) = [
        b
        for b in shell.widget.findChildren(QPushButton)
        if b.text() == text and b.isVisibleTo(shell.widget)
    ]
    button.click()


def check_pages(shell, tabs, areas):
    """Every tab: its areas, complete help, and no Apply, Preview or Refresh button of its own.

    A tab with several operations lists the buttons beside their settings in ``row_list``.
    """
    from PySide6.QtWidgets import QPushButton

    from fontlabapp.qt.help import missing_help

    for t, expected in zip(tabs, areas, strict=True):
        shell.tabs.setCurrentWidget(t.widget)
        assert sorted(t.page.areas) == sorted(expected.split()), type(t).__name__
        assert missing_help(shell.widget) == []
        beside = {b.text() for b in getattr(t, "row_list", ())}
        own = [b.text() for b in t.widget.findChildren(QPushButton) if b.text() not in beside]
        assert not [
            text for text in own if text.split()[0] in ("Apply", "Preview", "Refresh")
        ]
