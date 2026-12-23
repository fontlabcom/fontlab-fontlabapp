# this_file: tests/test_studio_feature_live.py
"""Real connected Qt controls in the identity and feature studios; native font is a double."""

import importlib
import sys
from types import SimpleNamespace as NS

import pytest
from _studio_qt import assert_tabs_fit, studio_qt  # noqa: F401
from PySide6 import QtCore, QtWidgets


@pytest.fixture
def feature_studio(studio_qt, monkeypatch):  # noqa: F811
    import fontlabapp.fontui.feature_blocks as blocks
    import fontlabapp.glyphs.catalog.model as catalog
    from fontlabapp import fontui
    from fontlabapp.core import completion, scripting

    monkeypatch.delitem(sys.modules, "fontlabapp.fontui.identity_tools", raising=False)
    adapter = importlib.import_module("fontlabapp.fontui.identity_tools")
    gui = NS(**vars(adapter.QtGui))

    class Dialog(QtWidgets.QDialog):
        palette = property(QtWidgets.QDialog.palette)

    class Label(QtWidgets.QLabel):
        font = property(QtWidgets.QLabel.font)

    class Line(QtWidgets.QLineEdit):
        text = property(QtWidgets.QLineEdit.text)

    class Combo(QtWidgets.QComboBox):
        currentIndex = property(QtWidgets.QComboBox.currentIndex)
        currentText = property(QtWidgets.QComboBox.currentText)
        count = property(QtWidgets.QComboBox.count)

    class Viewport(QtWidgets.QWidget):
        width = property(QtWidgets.QWidget.width)

    class Scroll(QtWidgets.QScrollArea):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setViewport(Viewport(self))

    class Attachment(QtWidgets.QWidget):
        def set_panels(self, panels):
            self.panels = panels

    gui.QDialog, gui.QLabel, gui.QLineEdit, gui.QComboBox, gui.QScrollArea = (
        Dialog,
        Label,
        Line,
        Combo,
        Scroll,
    )
    monkeypatch.setitem(sys.modules, "PythonQt", NS(QtCore=QtCore, QtGui=gui))
    names = ["a", "a.sc", "b", "b.sc", "f", "i", "f_i", "BEm1", "BEm2", "BEi1", "BEf1"]
    package = NS(
        id=17,
        fgId=18,
        master="Regular",
        defaultMaster="Regular",
        masters=["Regular", "Bold"],
        findName=lambda name: (
            NS(isNull=False, findLayer=lambda layer: None) if name in names else None
        ),
    )
    groups = NS(
        items=lambda: [("Letters", NS(isFeaGroup=lambda: True))],
        getAsClassRecords=lambda: ["Letters:a b"],
    )
    native = NS(
        CurrentFont=lambda: NS(glyphs=[NS(name=name) for name in names], groups=groups),
        CurrentGlyph=lambda: NS(name="a"),
    )
    monkeypatch.setitem(sys.modules, "fontlab", native)
    monkeypatch.setattr(
        scripting, "names_selected_names", lambda *, limit=None: ["a"][:limit]
    )
    monkeypatch.setattr(scripting, "current_package", lambda *args: package)
    monkeypatch.setattr(
        scripting, "close_script_dialog", lambda panel, event, key, **kw: event.accept()
    )
    monkeypatch.setattr(completion, "install", lambda *args: NS(on_destroyed=[]))
    monkeypatch.setattr(
        scripting, "anchors_view_types", lambda: NS(AttachmentView=Attachment)
    )
    source = {
        "prefix": "",
        "features": [("liga", "feature liga { sub f i by f_i; } liga;")],
    }
    monkeypatch.setattr(blocks, "read_feature_blocks", lambda package: source)
    monkeypatch.setattr(
        catalog,
        "capture",
        lambda **kwargs: NS(rows=tuple((name, "U+0061", "") for name in names)),
    )
    monkeypatch.setattr(fontui, "app_shell", studio_qt.modules.appshell.AppShell)

    class Proof(studio_qt.modules.lifecycle.Owned):
        def __init__(self, font, **kwargs):
            super().__init__(kwargs["parent"])
            self.texts, self.targets = [], []

        def set_text(self, text):
            self.texts.append(text)

        def load(self, name, layer):
            self.targets.append((name, layer))

    monkeypatch.setattr(fontui, "metrics_preview", Proof)
    monkeypatch.setattr(fontui, "glyph_view", Proof)
    for name in list(sys.modules):
        if (
            name
            in (
                "fontlabapp.fonts.info.ui",
                "fontlabapp.features.editor.ui",
                "fontlabapp.glyphs.names.ui",
                "fontlabapp.contours.selection.panel.ui",
                "fontlabapp.glyphs.unicode.duplicates.ui",
            )
            or ".identity_tools." in name
        ):
            monkeypatch.delitem(sys.modules, name, raising=False)

    def make(studio):
        module = importlib.import_module("fontlabapp.studios." + studio + ".app")
        shell = module.show(font=dict.fromkeys(names), package=lambda: package)
        studio_qt.owned.append(shell)
        return shell

    make.names, make.source, make.package = names, source, package
    return make


def test_authoring_actual_controls_change_proof_and_keep_source_read_only(
    feature_studio,
):
    shell = feature_studio("feature_authoring")
    suffix, classes, viewer, random = [owner.panel for owner in shell.route_panels[:4]]
    assert suffix._preview_valid, suffix.status.text()
    assert "/a/a.sc" in shell.preview.texts[-1]
    suffix.suffix.setText("missing")
    assert shell.preview.texts[-1] == ""
    shell.tabs.setCurrentIndex(1)
    assert shell.preview.texts[-1] == "/a/b"
    header = classes.table.horizontalHeader()
    assert header.sectionSize(0) >= header.sectionSizeHint(0)
    classes.search.setText("missing")
    assert shell.preview.texts[-1] == ""
    shell.tabs.setCurrentIndex(2)
    viewer.feature.setCurrentIndex(1)
    assert shell.preview.texts[-1] == "/f/i/f_i"
    shell.tabs.setCurrentIndex(3)
    random.source_edit.setPlainText("a a.sc")
    shell._run_action("preview")
    assert shell.preview.texts[-1] == "/a/a.sc"
    assert shell.route_panels[3].ready()


def test_authoring_explorer_when_switching_reports_then_proof_tracks_active_report(
    feature_studio,
):
    from fontlabapp.qt.help import missing_help

    shell = feature_studio("feature_authoring")
    shell.tabs.setCurrentIndex(4)
    assert shell.tabs.tabText(4) == "Explorer"
    reports = shell.route_panels[4].panel
    assert [reports.tabText(i) for i in range(3)] == [
        "Alternates",
        "Ligatures",
        "Suffixes",
    ]
    assert shell.preview_button.isHidden() and shell.apply_button.isHidden()
    alternate = reports.currentWidget()
    alternate.base.setText("b")
    alternate.scope.setCurrentIndex(1)
    assert alternate.chosen_masters == ["Regular", "Bold"]
    assert shell.preview.texts[-1] == "/b/b.sc"
    assert not alternate.canvas.isHidden()
    assert missing_help(shell.widget) == []
    reports.setCurrentIndex(1)
    ligature = reports.currentWidget()
    assert shell.preview.texts[-1] == "/f/i/f_i"
    ligature.table.setCurrentCell(0, 0)
    assert shell.preview.texts[-1] == "/f_i"
    ligature.search.setText("f_f")
    assert shell.preview.texts[-1] == ""
    feature_studio.names.extend(["f_f", "orphan.sc"])
    shell._run_action("refresh")
    assert shell.preview.texts[-1] == "/f/f/f_f"
    assert "sub f f by f_f;" in ligature.snippet
    assert missing_help(shell.widget) == []
    reports.setCurrentIndex(2)
    shell._run_action("refresh")
    suffix = reports.currentWidget()
    assert suffix.rows == [("sc", 3, 2, "smcp")]
    assert shell.preview.texts[-1] == "/a/a.sc/b/b.sc"
    assert missing_help(shell.widget) == []
    suffix.table.setCurrentCell(-1, -1)
    assert shell.preview.texts[-1] == ""
    reports.setCurrentIndex(0)
    assert shell.preview.texts[-1] == "/b/b.sc"
    feature_studio.package.id = 18
    feature_studio.names.append("b.alt")
    shell._run_action("refresh")
    assert "no longer active" in shell.status.text()
    assert alternate.preview_names == ["b", "b.sc"]
    shell.close()
    assert all(panel.package is None for panel in (alternate, ligature, suffix))


def test_explorer_actual_base_suffix_and_table_controls_update_proof(feature_studio):
    shell = feature_studio("feature_explorer")
    alternate, ligature, suffix = [owner.panel for owner in shell.route_panels]
    alternate.base.setText("b")
    assert shell.preview.texts[-1] == "/b/b.sc"
    shell.tabs.setCurrentIndex(1)
    assert shell.preview.texts[-1] == "/f/i/f_i"
    ligature.search.setText("none")
    assert shell.preview.texts[-1] == ""
    shell.tabs.setCurrentIndex(2)
    assert "/a/a.sc" in shell.preview.texts[-1]
    header = suffix.table.horizontalHeader()
    assert header.sectionSize(0) >= header.sectionSizeHint(0)
    suffix.table.setCurrentCell(-1, -1)
    assert shell.preview.texts[-1] == ""


def test_authoring_explorer_when_master_changes_then_label_tracks_outline(
    feature_studio,
):
    shell = feature_studio("feature_authoring")
    shell.tabs.setCurrentIndex(4)
    alternate = shell.route_panels[4].panel.currentWidget()
    feature_studio.package.master = "Bold"
    alternate.base.setText("b")
    assert alternate.chosen_masters == ["Bold"]
    assert alternate.scope.currentText == "Current master (Bold)"


def test_authoring_explorer_when_escape_then_close_studio(feature_studio):
    from PySide6.QtTest import QTest

    shell = feature_studio("feature_authoring")
    shell.tabs.setCurrentIndex(4)
    reports = shell.route_panels[4].panel
    QTest.keyClick(reports.currentWidget().base, QtCore.Qt.Key_Escape)
    assert shell.closed


def test_nastaliq_actual_alternate_and_master_selectors_load_captured_target(
    feature_studio,
):
    shell = feature_studio("nastaliq_connections")
    panel = shell.route_panels[0].panel
    assert panel._preview_valid, panel.status.text()
    panel.family_pick.setCurrentIndex(panel.family_pick.findText("BEm"))
    panel.variant_pick.setCurrentIndex(panel.variant_pick.findText("BEm2"))
    panel.master_pick.setCurrentIndex(panel.master_pick.findText("Bold"))
    assert shell.preview.targets[-1] == ("BEm2", "Bold")
    assert panel.reload_button.isHidden()


def test_nastaliq_when_second_master_active_then_preview_starts_on_first(
    feature_studio,
):
    feature_studio.package.master = "Bold"
    shell = feature_studio("nastaliq_connections")
    panel = shell.route_panels[0].panel
    assert panel.master_pick.currentText == shell.preview.targets[-1][1] == "Regular"
    panel.master_pick.setCurrentIndex(1)
    panel.refresh()
    assert panel.master_pick.currentText == "Bold"


def test_nastaliq_when_missing_alternate_edited_then_explains_replacement(
    feature_studio,
):
    from fontlabapp.features.identity_tools.nastaliq_connections import editor

    choices = {("BEf1", "BEm"): "BEm99"}
    snippet = editor.connection_block(choices, set(feature_studio.names))
    feature_studio.source["features"] = [
        ("rlig", f"feature rlig {{\n{snippet}}} rlig;")
    ]
    panel = feature_studio("nastaliq_connections").route_panels[0].panel
    panel.left_pick.setCurrentIndex(panel.left_pick.findText("BEf1"))
    panel.family_pick.setCurrentIndex(panel.family_pick.findText("BEm"))
    assert editor.saved_choices(panel.source_view.toPlainText()) == choices
    assert "kept:" in panel.kept_view.toPlainText()
    panel.step_variant(1)
    assert "replaced:" in panel.kept_view.toPlainText()
    panel.step_variant(-1)
    assert not panel.drop_stale.isChecked()
    assert editor.saved_choices(panel.source_view.toPlainText()) == {}
    assert "removed:" in panel.kept_view.toPlainText()
    panel.refresh()
    panel.drop_stale.setChecked(True)
    assert "removed:" in panel.kept_view.toPlainText()
    assert "replaces its saved choice" in panel.kept_view.statusTip()
    assert "even when unticked" in panel.drop_stale.statusTip()


def test_refresh_reads_new_font_names_and_exact_feature_source(feature_studio):
    authoring = feature_studio("feature_authoring")
    explorer = feature_studio("feature_explorer")
    feature_studio.names.extend(["a.alt", "f_f"])
    feature_studio.source["features"] = [
        ("liga", "feature liga { sub f f by f_f; } liga;")
    ]
    authoring.tabs.setCurrentIndex(1)
    authoring._run_action("refresh")
    assert authoring.preview.texts[-1] == "/a/b"
    authoring.tabs.setCurrentIndex(2)
    viewer = authoring.route_panels[2].panel
    viewer.feature.setCurrentIndex(1)
    authoring.route_panels[2].reload()
    assert viewer.sources[1][1] == feature_studio.source["features"][0][1]
    assert authoring.preview.texts[-1] == "/f/f_f"
    for owner in explorer.route_panels:
        owner.reload()
    alternate, ligature, suffix = [owner.panel for owner in explorer.route_panels]
    assert "a.alt" in alternate.preview_names
    assert any(row[0] == "f_f" for row in ligature.rows)
    assert any(row[0] == "alt" for row in suffix.rows)


# First letters of the areas of each tab: extras, inputs, process. The Explorer tab
# holds three reports with a page each.
AREAS = {
    "glyph_identity": ["ip", "ip", "ip", "p"],
    "glyph_labels": ["ip", "ip", "ip", "ip", "p"],
    "character_consistency": ["p", "ip", "p"],
    "font_identity": ["p", "p", "ip"],
    "encoding_order": ["p", "ip", "p"],
    "feature_authoring": ["p", "ip", "p", "eip", ""],
    "feature_explorer": ["p", "p", "p"],
    "nastaliq_connections": ["eip"],
}


@pytest.mark.parametrize(
    "studio",
    [
        "glyph_identity",
        "glyph_labels",
        "character_consistency",
        "font_identity",
        "encoding_order",
        "feature_authoring",
        "feature_explorer",
        "nastaliq_connections",
    ],
)
def test_identity_studio_when_opened_then_every_tab_has_help(
    feature_studio, studio, monkeypatch
):
    import fontlabapp
    import fontlabapp.masters.layers.selection as selection
    from fontlabapp.core import scripting
    from fontlabapp.core.history import glyphs
    from fontlabapp.glyphs.unicode.duplicates import native, model
    from fontlabapp.qt.help import missing_help

    package = feature_studio.package
    package.isNull = False
    package.setMaster = lambda name: setattr(package, "master", name)
    package.instances = []
    package.versionMajor, package.versionMinor = 1, 2
    package.info = NS(
        familyName="Sample",
        styleName="Regular",
        openTypeNameDesigner="Designer",
        copyright="",
        note="",
        openTypeNameVersion="Version 1.002",
        versionMajor=1,
        versionMinor=2,
        unitsPerEm=1000,
    )
    feature_studio.names.append("A")
    records = [
        NS(
            name=name,
            id=i,
            mark=10,
            unicodes=[ord(name)] if len(name) == 1 else [],
        )
        for i, name in enumerate(feature_studio.names, start=100)
    ]
    records[-1].unicodes.append(65)
    mapped = {
        record.id: NS(
            name=record.name,
            id=record.id + 100,
            fgGlyphId=record.id,
            package=package,
            isNull=False,
            isValid=True,
            lastModified=NS(isValid=False),
            mark=record.mark,
            tags=["test"],
            note="Review " + record.name,
            layers=[NS(id=record.id + 200, name="Regular", shapes=[], autoLayer=False)],
        )
        for record in records
    }
    package.findFgId = mapped.get
    module = sys.modules["fontlab"]
    font = module.CurrentFont()
    font.id = package.fgId
    font.glyphs = records
    module.CurrentFont = lambda: font
    module.flWorkspace = NS(instance=lambda: NS(currentPackage=package))
    monkeypatch.setitem(vars(fontlabapp), "fontlab", module)
    legacy = [NS(name=r.name, mark=r.mark) for r in records]
    fl = NS(font=legacy, Selected=lambda index: legacy[index].name in ("b", "a"))
    monkeypatch.setitem(sys.modules, "FL", NS(fl=fl))
    monkeypatch.setitem(vars(fontlabapp), "FL", sys.modules["FL"])
    if studio == "encoding_order":
        package.findName = lambda name: NS(
            fgGlyph=next(g for g in records if g.name == name)
        )
    monkeypatch.setattr(
        scripting, "names_selected_names", lambda *, limit=None: ["b", "a"][:limit]
    )
    monkeypatch.setattr(scripting, "names_font_window_selection", lambda: ["b", "a"])
    monkeypatch.setattr(
        scripting, "names_font_glyphs", lambda: [(g.name, g.unicodes) for g in records]
    )
    monkeypatch.setattr(selection, "capture", lambda **kw: NS(glyph_names=["b", "a"]))
    monkeypatch.setattr(glyphs, "scan_auto_facts", lambda pkg: glyphs.auto_facts(()))
    monkeypatch.setattr(native, "current_package", lambda: package)

    shell = feature_studio(studio)
    assert_tabs_fit(shell)
    panels = [owner.panel for owner in shell.route_panels]
    if studio == "glyph_identity":
        assert all(panel.names == ["b", "a"] for panel in panels[:3])
        assert "all occurrences" in panels[3].tree.statusTip()
        from fontlabapp.glyphs.names.model import scan

        entry = scan().entries["A"]
        assert entry.record is not entry.glyph
        assert entry.record.id == entry.glyph.fgGlyphId != entry.glyph.id
        assert not hasattr(entry.record, "layers")
        assert not hasattr(entry.glyph, "unicodes")
        assert not hasattr(fl.font[-1], "id")
        duplicates = panels[3]
        group = duplicates.tree.topLevelItem(0)
        assert group.childCount() == 1
        assert group.child(0) == duplicates.items["A", 65]
        group.child(0).setCheckState(0, QtCore.Qt.Checked)
        assert duplicates.removals() == [("A", 65)]
        assert model.plan(duplicates.facts, duplicates.removals())[0][1] == ()
        with monkeypatch.context() as mismatch:
            mismatch.setattr(entry.glyph, "fgGlyphId", entry.record.id + 1)
            with pytest.raises(ValueError, match="mapping is inconsistent"):
                scan()
    if studio == "glyph_labels":
        assert panels[1].editor.toPlainText() == "Review b"
        labels = {
            label.text(): label.statusTip()
            for label in panels[0].findChildren(QtWidgets.QLabel)
        }
        assert labels["Action"] == panels[0].mode.statusTip()
        assert labels["Note"] == panels[0].note_input.statusTip()
        shell.tabs.setCurrentIndex(4)
        shell._run_action("preview")
        assert shell.route_panels[4].ready()
        assert shell.apply_button.isVisible() and shell.apply_button.isEnabled()
        panels[4].mode.setCurrentIndex(1)
        assert not shell.apply_button.isEnabled()
        assert shell.route_panels[4].accepted is None
        assert not shell.route_panels[4].ready()
        assert panels[4].candidates.toPlainText()
        assert missing_help(shell.widget) == []
        panels[4].mode.setCurrentIndex(0)
        assert not shell.apply_button.isEnabled()
        assert not shell.route_panels[4].ready()
        shell._run_action("preview")
        assert shell.apply_button.isEnabled()
        panels[4].mode.setCurrentIndex(1)
        shell._run_action("preview")
        assert shell.apply_button.isEnabled()
        panels[4].mode.setCurrentIndex(0)
        assert not shell.apply_button.isEnabled()
        assert shell.route_panels[4].accepted is None
    if studio == "character_consistency":
        assert shell.preview.texts[-1] == "/b/a/A"
        shell.tabs.setCurrentIndex(2)
        assert "typographic style names" in shell.preview_button.statusTip()
        assert "distinct names for each width" in shell.preview_button.statusTip()
    if studio == "font_identity":
        assert panels[0].fields["familyName"].text == "Sample"
        assert panels[1]._preview_valid, panels[1].status.text()
        assert panels[2].names == ["b", "a"]
    if studio == "encoding_order":
        assert panels[0].table.rowCount() == len(records), panels[0].status.text()
        assert shell.preview.texts[-1] == "/b/a"
        assert panels[1].insertion_name == "b"
        assert panels[2].table.rowCount() > 0, panels[2].status.text()
        assert shell.preview.texts[-1] == "/b/a", "The selection, until a row is chosen"
        shell.tabs.setCurrentIndex(0)
        order = panels[0].last_result["order"]
        panels[0].table.selectRow(1)
        chosen = panels[0].table.item(1, 0).text()
        assert shell.preview.texts[-1] == "".join(
            "/" + name for name in order[order.index(chosen) :]
        )
        shell.tabs.setCurrentIndex(2)
        panels[2].table.selectRow(0)
        assert panels[2].table.item(0, 0).text() == "Unicode bit 0"
        assert sorted(shell.preview.texts[-1].split("/")[1:]) == ["A", "a", "b", "f", "i"]
    if studio == "feature_explorer":
        assert panels[0].base.text == "b"
    assert shell.tabs.count() <= 5
    assert shell.about.text()
    for index in range(shell.tabs.count()):
        shell.tabs.setCurrentIndex(index)
        assert missing_help(shell.widget) == [], shell.tabs.tabText(index)
        title = shell.tabs.tabText(index)
        if studio in AREAS and index < len(shell.route_panels):
            panel = shell.route_panels[index].panel
            more = shell.route_panels[index].route.more
            page = getattr(panel, "page", None)
            assert "".join(sorted(key[0] for key in page.areas)) == AREAS[studio][index]
            in_bar = [getattr(panel, name) for name in more]
            own = [
                button.text()
                for button in panel.findChildren(QtWidgets.QPushButton)
                if not button.isHidden() and button not in in_bar
            ]
            assert not {"Refresh", "Reload", "Preview", "Apply", "Close"} & set(own)
            assert all(shell.action_bar.indexOf(button) >= 0 for button in in_bar)
        assert shell.about.text()
        if studio == "feature_authoring" and title in ("Classes", "Code"):
            assert shell.preview_button.isHidden() and shell.apply_button.isHidden()
        if index < len(shell.route_panels):
            route = shell.route_panels[index].route
            for action in ("refresh", "preview", "apply"):
                if getattr(route, action):
                    help_text = getattr(route, action + "_help")
                    assert (
                        help_text
                        and help_text in getattr(shell, action + "_button").statusTip()
                    )


def test_feature_studios_when_selection_read_fails_then_show_error_without_guessing(
    feature_studio, monkeypatch
):
    from fontlabapp.core import scripting

    def refuse():
        raise RuntimeError("Cannot read selection")

    monkeypatch.setattr(scripting, "names_selected_names", refuse)
    alternate = feature_studio("feature_explorer").route_panels[0].panel
    random = feature_studio("feature_authoring").route_panels[3].panel
    assert alternate.base.text == random.source_edit.toPlainText() == ""
    assert alternate.status.text() == random.status.text() == "Cannot read selection"
    alternate.base.setText("b")
    assert alternate.preview_names == ["b", "b.sc"]
    random.replace_check.setChecked(True)
    random.source_edit.setPlainText("a a.sc")
    assert not random.replace_check.isChecked()
