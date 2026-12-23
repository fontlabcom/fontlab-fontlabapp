# this_file: tests/test_outline_wrapper_identity.py
"""Outline previews must match planned edits across fresh FontLab wrappers."""

from types import SimpleNamespace

import pytest
from _contour_fakes import NNode, NShape, Package, Shell, curve
from _studio_qt import studio_qt  # noqa: F401

pytestmark = pytest.mark.usefixtures("studio_qt")


def test_linked_preview_when_wrappers_change_then_draws_moves_and_deletions():
    from fontlabapp.fontui.outline_editing import _after_edits

    contour = curve([])
    shape = NShape([contour])
    layer = SimpleNamespace(shapes=[shape])
    handle = contour.nodes()[1]
    moved = _after_edits("retract_handles", layer, [[(handle, 0, 0)]])
    assert dict(moved)[0, 0][1] == (0, 0, False)
    removed = _after_edits("delete_small_contours", layer, [(shape, contour)])
    assert dict(removed)[0, 0] is None


def test_retract_when_node_equality_is_unavailable_then_matches_by_id(monkeypatch):
    from fontlabapp.studios.outline_doctor.fixes import plan_retract

    monkeypatch.setattr(NNode, "__eq__", object.__eq__)
    layer = SimpleNamespace(shapes=[NShape([curve([])])])
    (issue,) = plan_retract(layer, {"selected": True}, SimpleNamespace(reference=None))
    assert issue.marks == ((0, 1), (0, 5))


def test_native_reads_return_distinct_wrappers_with_shared_state():
    package = Package()
    package.add("A", lambda log: ([NShape([curve(log)])], [("top", 10, 20)]))
    shell = Shell(package)

    def read():
        pkg = shell.package()
        glyph = pkg.findName("A")
        layer = glyph.findLayer("Regular")
        shape = layer.shapes[0]
        contour = shape.contours[0]
        return pkg, glyph, layer, shape, contour, contour.nodes()[0], layer.anchors[0]

    first, second = read(), read()
    for a, b in zip(first, second, strict=True):
        assert a is not b and a == b and a.id == b.id
    first[5].x = 17
    assert second[5].x == 17
