# this_file: src/fontlabapp/studios/font_audit/practical.py
# SPDX-License-Identifier: Apache-2.0 AND MIT
"""Font Audit with the Script menu’s category and case reports.

Category classification remains caller supplied: App never imports Glyport.
The XML is a selectable fragment, not a font edit or a file export.
"""

from typing import Any

from fontlabapp.studios import TabSpec
from . import TAB_TITLES
from .app import show as show_audit

ROUTES = tuple(
    ("Glyphs" if title == "Glyph table" else title, title) for title in TAB_TITLES
)


def glyph_reports(shell: Any, classify: Any) -> Any:
    """Switch between CSV and XML, keeping each report's own refresh and scope."""
    from PythonQt import QtGui
    from fontlabapp.fontui import category_report
    from .._kerning_ui import combo, get, row
    from .tabs import GlyphTableTab

    widget = QtGui.QWidget()
    layout = QtGui.QVBoxLayout(widget)
    picker = row(
        widget,
        layout,
        "Report",
        combo(widget, ("Glyph table CSV", "Category XML")),
        help="List glyph measurements for the selection or the whole font, or copy UFO categories for all glyphs.",
    )
    pages = QtGui.QStackedWidget(widget)
    layout.addWidget(pages)
    csv = GlyphTableTab(shell.font_audit)
    csv.layout.setContentsMargins(0, 0, 0, 0)
    pages.addWidget(csv.widget)
    xml = category_report(shell, classify)
    pages.addWidget(shell.embed(xml))

    def switch(*args: Any) -> None:
        pages.setCurrentIndex(get(picker.currentIndex))
        if get(picker.currentIndex) == 1:
            xml.refresh()

    picker.currentIndexChanged.connect(switch)

    def refresh() -> None:
        shell.font_audit.refresh()
        if get(picker.currentIndex) == 1:
            xml.refresh()

    shell.set_actions(widget, refresh=refresh)
    return widget


def report_tab(shell: Any, route: str) -> Any:
    """Guard both case reports against a change of active document."""
    from .app import studio_for
    from .tabs import TAB_CLASSES

    studio = studio_for(shell)
    tab = TAB_CLASSES[route](studio)
    if route == "Coverage":
        tab.case.case_coverage = guarded(studio, tab.case.case_coverage)
        tab.case.smallcaps = guarded(studio, tab.case.smallcaps)
    shell.set_actions(tab.widget, refresh=studio.refresh)
    return tab.widget


def guarded(studio: Any, action: Any) -> Any:
    """Fence report actions which use native current-font backends."""

    def run() -> Any:
        studio.package()
        return action()

    return run


def captured_package(getter: Any) -> Any:
    """Guard the selected package between explicit Refresh requests."""
    package = getter()
    identity = None if package is None else package.id

    def current() -> Any:
        active = getter()
        active_id = None if active is None else active.id
        if active_id != identity:
            raise ValueError("Activate the original font and refresh the report.")
        return package

    return current


def show(*, classify: Any = None, **kwargs: Any) -> Any:
    """Open all nine reports for the font active at launch."""
    kwargs["bind_package"] = captured_package
    specs = tuple(
        TabSpec(
            title,
            (lambda shell: glyph_reports(shell, classify))
            if route == "Glyph table"
            else (lambda shell, selected=route: report_tab(shell, selected)),
        )
        for title, route in ROUTES
    )
    return show_audit(task_specs=specs, **kwargs)
