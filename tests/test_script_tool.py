# this_file: tests/test_script_tool.py
"""One floating window for each script key (``show_script_tool``)."""

import sys
from types import SimpleNamespace as NS

from fontlabapp.core import scripting


class Tool:
    def __init__(self):
        self._connections, self.closed = [], False

    def close(self):
        self.closed = True
        scripting.release_script_tool(self, "owned")


def test_show_script_tool_when_opened_twice_then_old_one_is_released(monkeypatch):
    shown = []
    windows = NS(FlyPalette=lambda fly, escape: NS(show=lambda: shown.append(fly)))
    monkeypatch.setitem(sys.modules, "fontlabapp.fontui.fly_windows", windows)
    monkeypatch.setattr(sys, "_fontlab_samples", {}, raising=False)
    first = scripting.show_script_tool(Tool, "owned")
    second = scripting.show_script_tool(Tool, "owned")
    assert first.closed and shown == [first, second]
    assert sys._fontlab_samples == {"owned": second}
    second.close()
    assert sys._fontlab_samples == {}
