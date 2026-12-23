# this_file: tests/_hosting_fake.py
"""Stand-in for ``fontlabapp.fontui.hosting`` on the fake Qt of ``_cov_qt``.

The fake Qt cannot hold a real ``FlyWidget``. Tests that use it check the data and
the ownership of a tool; ``test_fontui_lab_fly.py`` checks the layout on real Qt.
"""

import importlib
import sys
from contextlib import contextmanager
from types import ModuleType
from types import SimpleNamespace as NS


@contextmanager
def fresh_modules(prefixes):
    """Import the modules under ``prefixes`` anew inside, then restore the old ones.

    A submodule is also an attribute of its package, so both places are cleared.
    """
    saved = _take(prefixes)
    try:
        yield
    finally:
        _take(prefixes)
        for name, module in saved.items():
            sys.modules[name] = module
            parent, _, leaf = name.rpartition(".")
            if parent in sys.modules:
                setattr(sys.modules[parent], leaf, module)


def _take(prefixes):
    found = {n: m for n, m in sys.modules.items() if n.startswith(prefixes)}
    for name in found:
        del sys.modules[name]
        parent, _, leaf = name.rpartition(".")
        if leaf in vars(sys.modules.get(parent, NS())):
            delattr(sys.modules[parent], leaf)
    return found


def _nothing(*args, **kwargs):
    return None


def _show_owned(owner, *args, **kwargs):
    owner.fly = None
    owner.widget.show()


def fake_hosting(qt):
    """The names the tools import, with plain fakes for the fly and its page."""
    module = ModuleType("fontlabapp.fontui.hosting")
    gui = qt.QtGui

    def host_tool(tool, content, title, preview="glyph"):
        box = content  # Qt destroys the page together with its dialog
        area = NS(addWidget=_nothing, addLayout=_nothing, addStretch=_nothing)
        tool.page = NS(
            widget=box,
            inputs=area,
            process=area,
            extras=area,
            process_row=lambda text, control, help="": control,
            add_row=lambda area, text, control, *args, **kwargs: control,
        )
        tool.status = gui.QLabel(content)
        tool.fly = NS(
            widget=box,
            status=tool.status,
            preview=None,
            refresh_button=gui.QPushButton("Refresh", content),
            apply_button=gui.QPushButton("Apply", content),
            actions={},
            set_status=tool.status.setText,
            set_preview=_nothing,
            _update_actions=_nothing,
        )
        tool.fly.set_actions = lambda page, **actions: tool.fly.actions.update(actions)
        return tool.fly

    def add_browser(tool, browser, refresh):
        tool.fly.refresh_button.clicked.connect(lambda *args: refresh())

    module.host_tool, module.add_browser = host_tool, add_browser
    module.add_text = module.add_sequence = module.open_tool = _nothing
    module.leave_tool = module.flatten = _nothing
    module.show_owned = _show_owned
    module.favour_preview = module.open_fly = module.reopen_fly = _nothing
    module.show_view = module.add_preview = module.host_fly = _nothing
    # The older preview has the same ``set_glyph``, ``name`` and ``font``.
    module.__getattr__ = lambda name: _preview(name)
    return module


def _no_layout(window):
    window.fly = None


def plain_hosting(monkeypatch):
    """The tool windows open without the Fly page: for tests of their launch only."""

    def show_hosted(kind, key, layout):
        scripting = importlib.import_module("fontlabapp.core.scripting")
        return scripting.show_script_dialog(kind, key)

    for name, module in (
        ("hosting", NS(show_hosted=show_hosted, open_fly=_nothing, reopen_fly=_nothing)),
        ("_window_layouts", NS(character_map=None, sidebearing_marker=None, copy_layers=None, text_holder=_no_layout)),
        ("_tool_layouts", NS(component_graph=None, find_files=None, reference_image=None, snapshot=None)),
    ):
        monkeypatch.setitem(sys.modules, "fontlabapp.fontui." + name, module)


def fake_layouts():
    """Every function of ``_lab_layouts`` as a no-op: the editors keep their own layout."""
    module = ModuleType("fontlabapp.fontui._lab_layouts")
    module.__getattr__ = lambda name: _nothing
    return module


def _preview(name):
    if name != "GlyphPane":
        raise AttributeError(name)
    return importlib.import_module("fontlabapp.fontui.preview").Preview
