# this_file: tests/test_kerning_read_guard.py
"""Kerning classes are read only after the background save is stopped (Fontlab/fl#8771)."""

from types import SimpleNamespace

import pytest

from fontlabapp.core import edit_guards, scripting


@pytest.fixture
def events(monkeypatch):
    log: list[str] = []

    def stop(native=None):
        log.append("stop")

    monkeypatch.setattr(edit_guards, "stop_background_save", stop)
    return log


class Kerning:
    def __init__(self, log):
        self.log = log

    @property
    def groups(self):
        self.log.append("read")
        return {}

    def items(self):
        self.log.append("read")
        return []

    def get(self, key):
        return None


def package(log):
    def kerning(master):
        log.append("open")
        return Kerning(log)

    return SimpleNamespace(kerning=kerning)


@pytest.mark.parametrize(
    "read",
    [
        lambda p: scripting.kerning_classes(p, "Regular"),
        lambda p: scripting.kerning_class_lists(p, "Regular"),
        lambda p: scripting.kerning_pairs(p, "Regular"),
        lambda p: scripting.kerning_layout(p, [], "Regular"),
    ],
    ids=["classes", "class_lists", "pairs", "layout"],
)
def test_reader_when_called_then_stops_save_before_reading(events, read):
    read(package(events))

    assert events[0] == "stop", f"the kerning was opened before the guard: {events}"
    assert "open" in events, "the reader did not reach the kerning"


def test_validate_pair_when_it_reads_the_classes_then_stops_save_first(events, monkeypatch):
    from fontlabapp.kerning import batch

    monkeypatch.setattr(batch, "stop_background_save", lambda: events.append("stop"))
    font = package(events)
    font.masters = ["Regular"]
    font.findName = lambda name: SimpleNamespace(isNull=False)

    batch.validate_pair(font, "Regular", ("A", "V"), groups={})
    assert events == [], "given classes need no read"
    batch.validate_pair(font, "Regular", ("A", "V"))
    assert events == ["stop", "open", "read"]
