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
    route
    for title in TAB_TITLES
    for route in (
        (("Glyphs", title), ("Categories", "Categories"))
        if title == "Glyph table"
        else ((title, title),)
    )
)


def glyph_reports(shell: Any, classify: Any) -> Any:
    """Category XML as its own tab: read again when the user opens or refreshes it."""
    from fontlabapp.fontui import category_report
    from fontlabapp.ui import FlyPage

    page = FlyPage(None, say=shell.set_status)
    xml = category_report(shell, classify, tab=page.widget)
    page.process.addWidget(page.embed(xml), 1)
    page.on_shown = xml.refresh

    def refresh() -> None:
        shell.font_audit.refresh()
        xml.refresh()

    shell.set_actions(page.widget, refresh=refresh, primary="refresh")
    return page.widget


def report_tab(shell: Any, route: str) -> Any:
    """Guard both case reports against a change of active document."""
    from .app import studio_for
    from .tabs import TAB_CLASSES, bind

    studio = studio_for(shell)
    tab = TAB_CLASSES[route](studio)
    if route == "Coverage":
        tab.case.case_coverage = guarded(studio, tab.case.case_coverage)
        tab.case.smallcaps = guarded(studio, tab.case.smallcaps)
    return bind(shell, tab, studio.refresh)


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
            if route == "Categories"
            else (lambda shell, selected=route: report_tab(shell, selected)),
        )
        for title, route in ROUTES
    )
    return show_audit(task_specs=specs, **kwargs)
