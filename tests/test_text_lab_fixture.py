# this_file: tests/test_text_lab_fixture.py
"""The ``lab`` fixture lists windows with the collector off, or a dying dialog crashes Python."""

import gc
import sys
from types import SimpleNamespace

import pytest

from _studio_qt import studio_qt  # noqa: F401
from _text_lab import lab  # noqa: F401


@pytest.fixture
def listing_states():
    """Set up before ``lab``, so the check runs after its teardown."""
    states = []
    yield states
    assert states == [False], "the window listing must run once, with GC disabled"


def test_lab_when_torn_down_then_windows_listed_with_gc_disabled(
    listing_states,
    lab,  # noqa: F811
):
    assert gc.isenabled(), "the check needs the collector on before teardown"
    sys.modules["PythonQt"].QtGui.QApplication = SimpleNamespace(
        topLevelWidgets=lambda: listing_states.append(gc.isenabled()) or []
    )
