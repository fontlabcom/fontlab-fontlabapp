# this_file: tests/test_studio_tool_page.py
"""The pieces that the anchor, mark and component tools share."""

from types import SimpleNamespace

from _studio_qt import studio_qt  # noqa: F401


def test_selection_input_when_named_then_counts_and_reports_current(studio_qt):  # noqa: F811
    from fontlabapp.studios import _tool_page

    seen, reads = [], []
    box = _tool_page.SelectionInput(
        None, read=lambda: reads.append(True), on_current=seen.append
    )
    box.set_names(["a", "b"])
    assert box.caption.text() == "Glyphs (2)"
    box.view.setCurrentRow(1)
    assert seen[-1] == "b"
    box.set_names([f"g{n}" for n in range(_tool_page.LISTED + 1)])
    assert box.caption.text() == f"Glyphs ({_tool_page.LISTED + 1})"
    assert box.view.count() == _tool_page.LISTED


def test_tab_text_when_set_then_status_of_that_tab(studio_qt):  # noqa: F811
    from fontlabapp.studios import _tool_page

    said, tab = [], object()
    shell = SimpleNamespace(set_status=lambda text, where: said.append((text, where)))
    status = _tool_page.TabText(shell, tab)
    status.setText("3 changes")
    assert status.text() == "3 changes"
    assert said == [("3 changes", tab)]


def test_master_ticks_when_rows_set_then_ticked_ignores_unknown_rows(studio_qt):  # noqa: F811
    from fontlabapp.studios import _tool_page

    ticks = _tool_page.MasterTicks(None)
    ticks.set_masters(["Light", "Bold"])
    ticks.set_ticked([1, 7])
    assert ticks.ticked() == [1]


def test_master_ticks_when_rows_replaced_then_only_checked_ones_tick(studio_qt):  # noqa: F811
    from fontlabapp.studios import _tool_page

    ticks = _tool_page.MasterTicks(None)
    ticks.set_rows([("Light",), ("Bold",)], [False, True])
    assert ticks.ticked() == [1]
