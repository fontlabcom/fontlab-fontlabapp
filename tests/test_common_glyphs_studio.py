# this_file: tests/test_common_glyphs_studio.py
"""Open the report from Coverage with no current font, on real offscreen Qt."""

import sys
from types import SimpleNamespace as NS

from _studio_qt import studio_qt  # noqa: F401
from test_common_glyphs_capture import host
from test_studio_feature_live import feature_studio  # noqa: F401

from fontlabapp.glyphs.common import lifetime
from fontlabapp.qt.help import missing_help


def test_coverage_when_no_current_font_then_common_glyphs_and_literal_copy(
    feature_studio, studio_qt, monkeypatch
):
    from fontlabapp import fontui
    from fontlabapp.core import scripting
    from fontlabapp.studios.character_consistency.app import show

    native, packages, fonts = host()
    for font in fonts:
        font.glyphs.extend(
            [NS(name="A-cy.ss01", unicodes=[]), NS(name="odd", unicodes=[])]
        )
    fonts[0].glyphs.append(NS(name="onlyHere", unicodes=[]))
    fonts[1].glyphs[0].unicodes = [98]
    native.CurrentFont = native.MainWindow = lambda: None
    monkeypatch.setitem(sys.modules, "fontlab", native)
    monkeypatch.setattr(scripting, "current_package", lambda *args: None)
    monkeypatch.setattr(fontui, "current_font", lambda: None)
    glyphdata = NS(
        GLYPHDATA=NS(
            names={"a": {"name": "a"}, "A-cy": {"production": "uni0410"}},
            alternative_names={},
            production_names={},
        ),
        get_glyph=lambda name: NS(production_name=name.replace("A-cy", "uni0410")),
    )
    monkeypatch.setitem(sys.modules, "glyphsLib", NS(glyphdata=glyphdata))
    shell = show(package=lambda: None, tab="Character Set Compare")
    studio_qt.owned.append(shell)
    coverage = shell.route_panels[1].panel
    assert missing_help(shell.widget) == []
    coverage.common_button.click()
    panel = lifetime.current()
    assert panel is not None, coverage.status.text()
    studio_qt.owned.append(panel)
    assert missing_help(panel) == []
    assert panel.snapshot["production_names"] == "uni0410.ss01 a [unknown:odd] "
    assert panel.snapshot["unicode_by_font"][0]["glyphs"]["a"] == ["U+0061", "U+0041"]
    sent = []
    panel.literal_copy.sink = sent.append
    panel.copy_characters_button.click()
    panel.copy_report_button.click()
    assert [mime.text() for mime in sent] == ["a ", panel.snapshot["source_text"]]
    for mime in sent:
        mime.deleteLater()
    packages.pop()
    fonts.pop()
    panel.refresh_button.click()
    assert panel.snapshot["glyph_names"] == ["a", "A-cy.ss01", "odd", "onlyHere"]
    packages.clear()
    fonts.clear()
    coverage.common_button.click()
    assert "Insufficient" in coverage.status.text()
    assert lifetime.current() is panel
