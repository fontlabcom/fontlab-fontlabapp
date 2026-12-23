# this_file: tests/test_studio_encoding_order.py
"""Bound selection polling for the Encoding and Order proof pane."""

from types import SimpleNamespace as NS

import pytest
from test_identity_tools_shell import setup, studio_qt  # noqa: F401


@pytest.fixture
def order_studio(setup, monkeypatch):  # noqa: F811
    from fontlabapp.core import scripting
    from fontlabapp.studios.encoding_order import app

    polls, texts = [], []
    font = [NS(name=f"g{i}") for i in range(150)]
    fl = NS(font=font, Selected=lambda i: polls.append(i) or i % 2 == 0)
    monkeypatch.setattr(scripting, "_native", lambda name: NS(fl=fl))

    class Proof(setup.qt.modules.lifecycle.Owned):
        def set_text(self, text):
            texts.append(text)

    class Panel(setup.gui.QWidget):
        def __init__(self, path, factory, parent, **kwargs):
            super().__init__(parent)
            self.table = setup.gui.QTableWidget(1, 1, self)
            self.table.setItem(0, 0, setup.gui.QTableWidgetItem("g1"))

        def proof_text(self, limit=None):
            assert limit in (None, 60)
            return "/g1" if self.table.currentRow() == 0 else ""

    monkeypatch.setattr(app.fontui, "identity_panel", Panel)
    monkeypatch.setattr(
        app.fontui, "metrics_preview", lambda font, **kw: Proof(kw["parent"])
    )
    shell = app.show(font={g.name for g in font}, package=lambda: setup.state.package)
    setup.qt.owned.append(shell)
    return shell, polls, texts


def test_order_and_coverage_stop_after_60_selected_names(order_studio):
    shell, polls, texts = order_studio
    for index in (0, 2, 0):
        shell.tabs.setCurrentIndex(index)
        assert texts[-1] == "".join(f"/g{i}" for i in range(0, 120, 2))
        assert polls == list(range(119))
        polls.clear()


def test_order_when_row_selected_then_skips_selection_proof_on_return(order_studio):
    shell, polls, texts = order_studio
    shell.route_panels[0].panel.table.setCurrentCell(0, 0)
    shell.tabs.setCurrentIndex(2)
    polls.clear()
    texts.clear()
    shell.tabs.setCurrentIndex(0)
    assert texts == ["/g1"]
    assert polls == []


def test_selection_limit_applies_only_to_the_proof(order_studio):
    from fontlabapp.core import scripting

    _, polls, _ = order_studio
    polls.clear()
    with pytest.raises(ValueError, match="positive"):
        scripting.names_selected_names(limit=0)
    assert polls == []
    assert scripting.names_selected_names() == [f"g{i}" for i in range(0, 150, 2)]
