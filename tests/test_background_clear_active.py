# this_file: tests/test_background_clear_active.py
"""Read-only resolver guard, never the initializing activeLayer/isActive getter."""

import pytest
from test_background_clear_native import setup


def test_active_mask_refuses_before_history_without_initializing_other_glyphs(
    monkeypatch,
):
    backend, package, glyph, body, mask, aux, log, *_ = setup(monkeypatch)
    glyph.updateActiveLayer = lambda set: mask
    source = backend.capture()
    with pytest.raises(ValueError, match="active background"):
        backend.apply(source, False)
    assert not log and mask in glyph.layers


@pytest.mark.parametrize("masters", [False, True])
def test_clear_when_separate_mask_owner_locked_then_no_history(monkeypatch, masters):
    backend, _, glyph, body, mask, _, log, *_ = setup(monkeypatch)
    body.isLocked = True
    with pytest.raises(ValueError, match="is locked"):
        backend.apply(backend.capture(), masters)
    assert not log and mask in glyph.layers


def test_locked_mask_refuses_even_if_resolver_hides_actual_locked_pointer(monkeypatch):
    backend, package, glyph, body, mask, aux, log, *_ = setup(monkeypatch)
    mask.isLocked = True
    glyph.updateActiveLayer = lambda set: body
    source = backend.capture()
    with pytest.raises(ValueError, match="locked background"):
        backend.apply(source, False)
    assert not log and mask in glyph.layers


def test_null_pointer_safe_resolver_never_initializes_active_getter(monkeypatch):
    backend, package, glyph, body, mask, aux, log, *_ = setup(monkeypatch)
    calls = []

    def resolve(set):
        assert set is False
        calls.append(set)
        return body

    glyph.updateActiveLayer = resolve
    source = backend.capture()
    assert calls == [False, False]
    assert backend.apply(source, False)["backgrounds"] == 1
    assert calls == [False] * 6


def test_changed_active_resolver_refuses_stale_table_before_history(monkeypatch):
    backend, package, glyph, body, mask, aux, log, *_ = setup(monkeypatch)
    glyph.updateActiveLayer = lambda set: body
    source = backend.capture()
    glyph.updateActiveLayer = lambda set: aux
    with pytest.raises(ValueError, match="stale"):
        backend.apply(source, False)
    assert not log


@pytest.mark.parametrize("fault", ["none", "null", "invalid", "foreign"])
def test_unreadable_nonempty_active_resolver_never_authorizes_a_write(
    monkeypatch, fault
):
    from types import SimpleNamespace as S

    backend, package, glyph, body, mask, aux, log, *_ = setup(monkeypatch)
    if fault == "none":
        resolved = None
    else:
        resolved = S(
            id=10,
            isNull=fault == "null",
            isValid=fault != "invalid",
            glyph=S(id=999 if fault == "foreign" else 1),
        )
    glyph.updateActiveLayer = lambda set: resolved
    with pytest.raises(ValueError, match="resolver"):
        backend.capture()
    assert not log


@pytest.mark.parametrize("masters", [False, True])
@pytest.mark.parametrize("protected", ["locked", "automatic", "locked background", "both"])
def test_clear_protected_masters_before_history(monkeypatch, masters, protected):
    from test_background_clear_capture import native_layer

    backend, _, glyph, body, mask, aux, log, *_ = setup(monkeypatch)
    second = native_layer(13, "mask.Bold", mask=True, service=True)
    second.glyph = glyph
    glyph.layers.append(second)
    aux.name = "Bold"
    aux.getMaskLayer = lambda create: second if second in glyph.layers else None
    body.isLocked = protected in ("locked", "both")
    mask.isLocked = protected == "locked background"
    body.autoLayer = protected == "automatic"
    aux.autoLayer = protected == "both"
    result = backend.apply(backend.capture(), masters)
    assert "A (Regular)" in result["skip_note"] and mask in glyph.layers
    if protected == "both":
        assert result["skipped_count"] == 2 and result["backgrounds"] == 0
        assert "A (Bold)" in result["skip_note"] and "automatic" in result["skip_note"]
        assert not log and second in glyph.layers
    else:
        assert result["skipped_count"] == result["backgrounds"] == 1
        assert protected in result["skip_note"]
        assert log == [("history", 12, 0), ("history", 1, 0), ("remove", 13), ("notify", (12, 1))]


def test_clear_automatic_single_target_names_layer(monkeypatch):
    backend, _, _, body, _, _, log, *_ = setup(monkeypatch)
    body.autoLayer = True
    with pytest.raises(ValueError, match=r"A \(Regular\).*automatic"):
        backend.apply(backend.capture(), False)
    assert not log


@pytest.mark.parametrize("flag,reason", [("isLocked", "locked"), ("autoLayer", "automatic")])
def test_master_clear_keeps_mask_shared_with_protected_auxiliary(monkeypatch, flag, reason):
    from test_background_clear_capture import native_layer

    backend, _, glyph, body, mask, aux, log, *_ = setup(monkeypatch)
    aux.getMaskLayer = body.getMaskLayer
    setattr(aux, flag, True)
    second = native_layer(13, "mask.Bold", mask=True, service=True)
    bold = native_layer(14, "Bold")
    bold.getMaskLayer = lambda create: second if second in glyph.layers else None
    bold.checkInitHistoryState = lambda zero: log.append(("history", bold.id, zero))
    second.glyph = bold.glyph = glyph
    glyph.layers.extend((bold, second))
    result = backend.apply(backend.capture(), True)
    assert result["skipped"] == (
        f"A (Regular) — shares its background with {reason} layer Regular.copy",
    )
    assert mask in glyph.layers and second not in glyph.layers
    assert log[-1] == ("notify", (14, 1))
