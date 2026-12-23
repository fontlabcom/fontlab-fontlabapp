# this_file: tests/test_layer_selection.py
"""Owned native-shaped selection records: no native host or reference code."""

from types import SimpleNamespace as NS

import pytest

import fontlabapp.masters.layers.selection as api
from fontlabapp.core import scripting


class Widget:
    def __init__(self, kind, parent=None):
        self.kind, self.parent = kind, parent

    def inherits(self, kind):
        return kind == self.kind

    def parentWidget(self):
        return self.parent


@pytest.fixture
def source(monkeypatch):
    regular, bold = (
        NS(id=11, name="Regular", isNull=False),
        NS(id=12, name="Bold", isNull=False),
    )
    package = NS(id=1, fgId=100, isNull=False, master="Regular", path="/f/a.vfj")
    glyph = NS(id=2, name="A", package=NS(id=1), isNull=False, activeLayer=regular)
    glyph.findLayer = lambda name: {"Regular": regular, "Bold": bold}.get(name)
    package.findName = lambda name: glyph if name == "A" else None
    workspace = NS(
        currentPackage=package,
        activeFontPanel=Widget("FontWindow", Widget("YFrameWindow")),
    )
    legacy = NS(
        font=type(
            "Font",
            (),
            {
                "file_name": "/f/a.vfj",  # FontLab 9 legacy Font: no id
                "__len__": lambda self: 1,
                "__getitem__": lambda self, n: NS(name="A"),
            },
        )(),
        Selected=lambda index: True,
    )

    def info(layer="", selected=True, active=False):
        return NS(
            isSelected=selected,
            isActive=active,
            glyph=glyph,
            symbol=NS(layerName=layer),
        )

    records = [info("Bold"), info("Regular"), info("Bold"), info("Regular", False)]
    block = NS(id=21, glyphsCount=lambda: len(records), getGlyphAt=lambda i: records[i])
    canvas = NS(
        id=20,
        isNull=False,
        viewPort=Widget("QWidget", Widget("GlyphWindow")),
        textBlocks=lambda: [block],
    )
    workspace.getActiveCanvas = lambda: canvas
    messages = []
    native = NS(
        CurrentFont=lambda: NS(id=100),
        flWorkspace=NS(instance=lambda: workspace),
        MainWindow=lambda: NS(statusBar=lambda: NS(showMessage=messages.append)),
    )
    lookup = lambda name: native if name == "fontlab" else NS(fl=legacy)
    monkeypatch.setattr(api, "_native", lookup)
    monkeypatch.setattr(scripting, "_native", lookup)
    return NS(
        workspace=workspace,
        messages=messages,
        package=package,
        glyph=glyph,
        records=records,
        canvas=canvas,
        block=block,
        info=info,
        regular=regular,
        bold=bold,
        legacy=legacy,
    )


def capture():
    return api.capture(api.monotonic() + 2)


def test_font_window_reads_actual_selection_and_matching_master_without_writes(source):
    # The fixture also serves legacy background tools. The proof host lacks fgId.
    del source.package.fgId
    result = capture()
    assert result.glyph_names == ("A",)
    (row,) = result.occurrences
    assert row.package is source.package and row.glyph is source.glyph
    assert row.layer is source.regular and row.block_id == 0 and row.index == 0
    assert row.layer_id == 11 and row.glyph_id == 2 and row.package_id == 1
    assert result.context[2] == "font" and result.carriers


def test_editor_occurrences_keep_duplicates_order_and_explicit_mixed_layers(source):
    source.workspace.activeFontPanel = None
    result = capture()
    assert [row.layer_id for row in result.occurrences] == [12, 11, 12]
    assert [row.index for row in result.occurrences] == [0, 1, 2]
    assert result.context == (1, "Regular", "editor", 20, (21,))
    source.records[:] = [None, source.info("", False, True)]
    (row,) = capture().occurrences
    assert row.layer is source.regular and row.index == 1


def test_editor_capture_rejects_same_id_mask_switch_between_reads(source):
    source.workspace.activeFontPanel = None
    view = NS(**vars(source.regular), isGeometryView=True)
    source.records[:] = [source.info()]
    slots = iter((source.regular, view))

    def read_slot(index):
        source.records[index].activeLayer = next(slots)
        return source.records[index]

    source.block.getGlyphAt = read_slot
    with pytest.raises(ValueError, match="changed"):
        capture()


@pytest.mark.parametrize("problem", ["glyph", "layer", "foreign", "master"])
def test_invalid_selected_records_never_return_a_partial_prefix(source, problem):
    source.workspace.activeFontPanel = None
    if problem == "glyph":
        source.records[1].glyph = None
    if problem == "layer":
        source.records[1].symbol.layerName = "Missing"
    if problem == "foreign":
        source.glyph.package.id = 8
    if problem == "master":
        source.glyph.activeLayer = None
        source.records[1].symbol.layerName = ""
    with pytest.raises(ValueError):
        capture()


def test_missing_font_or_wrong_document_has_a_clear_refusal(source):
    source.workspace.currentPackage = None
    with pytest.raises(ValueError, match="font"):
        capture()
    source.workspace.currentPackage = source.package
    source.workspace.activeFontPanel = None
    source.canvas.viewPort = Widget("Preview")
    with pytest.raises(ValueError, match="Glyph window"):
        capture()
    source.workspace.getActiveCanvas = lambda: None
    with pytest.raises(ValueError, match="Glyph window"):
        capture()


def test_empty_selection_is_empty_without_current_glyph_fallback(source):
    source.legacy.Selected = lambda index: False
    assert capture().occurrences == ()
    source.workspace.activeFontPanel = None
    source.records[:] = [source.info("", False)]
    assert capture().occurrences == ()


def test_changed_occurrences_or_document_between_two_reads_refuse(source):
    source.workspace.activeFontPanel = None
    count = [0]

    def blocks():
        count[0] += 1
        if count[0] == 2:
            source.records[0].symbol.layerName = "Regular"
        return [source.block]

    source.canvas.textBlocks = blocks
    with pytest.raises(ValueError, match="changed"):
        capture()


def test_deadline_expires_during_bounded_editor_scan_without_returning_prefix(
    source, monkeypatch
):
    source.workspace.activeFontPanel = None
    clock = [0.0]
    monkeypatch.setattr(api, "monotonic", lambda: clock[0])

    def read(index):
        clock[0] = 3.0
        return source.records[index]

    source.block.getGlyphAt = read
    with pytest.raises(TimeoutError):
        api.capture(2.0)


def test_editor_uses_displayed_layer_and_refuses_uneditable_targets(source) -> None:
    source.workspace.activeFontPanel = None
    info = source.info()
    source.records[:] = [info]
    info.activeLayer = source.bold
    info.isEditable = True
    assert capture().occurrences[0].layer is source.bold
    info.isEditable = False
    assert capture().occurrences[0].layer is source.bold
    with pytest.raises(ValueError, match="locked"):
        api.capture(api.monotonic() + 2, editing=True)


def test_paste_order_uses_first_selected_name_even_without_a_layer(source, monkeypatch) -> None:
    from fontlabapp.fonts.identity_tools.encoding_order import paste

    source.workspace.activeFontPanel = None
    first = source.records[0]
    first.activeLayer = None
    first.glyph = NS(id=3, name="B", package=source.package, isNull=False)
    monkeypatch.setattr(paste, "capture_names", lambda: ("A", "B"))
    assert api.capture(api.monotonic() + 2, names_only=True).glyph_names == ("B", "A", "A")
    assert paste.capture_order() == (("A", "B"), "B")
    source.records[:] = [first]
    assert paste.capture_order() == (("A", "B"), "B")
    assert not source.messages


def test_null_slot_never_falls_back_to_shared_layer(source) -> None:
    source.workspace.activeFontPanel = None
    slot = source.records[1]
    slot.activeLayer = None
    slot.isEditable = False
    with pytest.raises(ValueError, match="displayed layer") as caught:
        api.capture(api.monotonic() + 2, editing=True)
    assert "intermediate" not in str(caught.value)
    assert not source.messages
    assert [row.index for row in capture().occurrences] == [0, 2]
    assert "Skipped A" in source.messages[-1]
    assert "intermediate" not in source.messages[-1]
    source.records[:] = [slot]
    with pytest.raises(ValueError, match="No layer is displayed.*A"):
        capture()


@pytest.mark.parametrize("flag", ["isLocked", "autoLayer", "contentLocked"])
def test_outline_references_allow_locked_masters_but_keep_the_edit_gate(source, flag):
    source.workspace.activeFontPanel = None
    layer = source.bold
    layer.isMasterLayer = True
    layer.autoLayer = flag == "autoLayer"
    layer.isLocked = flag == "isLocked"
    layer.shapes = [NS(contentLocked=flag == "contentLocked")]
    source.records[0].isEditable = False
    selected = api.capture(api.monotonic() + 2, editing="outline")
    assert [r.layer_id for r in selected.occurrences] == [12, 11, 12]
    with pytest.raises(ValueError, match="locked"):
        api.capture(api.monotonic() + 2, editing=True)
    layer.isMasterLayer = False
    with pytest.raises(ValueError, match="instance"):
        api.capture(api.monotonic() + 2, editing="outline")
    layer.isMasterLayer = True
    layer.isLocked = layer.autoLayer = layer.shapes[0].contentLocked = False
    with pytest.raises(ValueError, match="instance"):
        api.capture(api.monotonic() + 2, editing="outline")


@pytest.mark.parametrize(
    "role", ["hasLocation", "isMaskLayer", "isService", "isGeometryView"]
)
def test_locked_instance_or_auxiliary_never_supplies_outline_reference(source, role):
    source.workspace.activeFontPanel = None
    source.records[0].isEditable = False
    layer = source.bold
    layer.isMasterLayer = layer.isLocked = True
    layer.autoLayer = False
    setattr(source.records[0].symbol if role == "hasLocation" else layer, role, True)
    with pytest.raises(ValueError, match="instance"):
        api.capture(api.monotonic() + 2, editing="outline")


@pytest.mark.parametrize("size", [50, 500])
def test_outline_font_selection_scans_once_per_action(source, monkeypatch, size):
    ticks = [0.0]
    calls = []
    monkeypatch.setattr(api, "monotonic", lambda: ticks[0])
    monkeypatch.setattr(scripting, "monotonic", lambda: ticks[0])
    names = [f"g{i}" for i in range(size)]
    glyphs = {
        name: NS(id=i, name=name, isNull=False, package=source.package,
                 findLayer=source.glyph.findLayer)
        for i, name in enumerate(names)
    }
    source.package.findName = glyphs.get

    class Font(list):
        id = 100

    source.legacy.font = Font(glyphs.values())

    def selected(index):
        calls.append(index)
        ticks[0] += 0.0021
        return True

    source.legacy.Selected = selected
    for _ in range(2):
        calls.clear()
        result = api.capture(ticks[0] + 2, editing="outline")
        assert result.glyph_names == tuple(names)
        assert calls == list(range(size))


def test_font_context_when_every_read_gives_a_new_panel_wrapper_then_equal(source):
    """Finding R17-1: a freed wrapper must not make an unchanged font look changed."""

    class Workspace:
        currentPackage = source.package

        @property
        def activeFontPanel(self):
            return Widget("FontWindow", Widget("YFrameWindow"))

    native = api._native("fontlab")
    native.flWorkspace = NS(instance=Workspace)
    first, second = capture(), capture()
    assert first == second and first.carriers[0] is not second.carriers[0]
