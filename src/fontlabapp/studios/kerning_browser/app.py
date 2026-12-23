# this_file: src/fontlabapp/studios/kerning_browser/app.py
# SPDX-License-Identifier: Apache-2.0
"""Kerning Browser window assembly: shell, shared ``Tool`` state and the read-only TMetrics preview."""

from typing import Any

from fontlabapp.qt.help import set_help

from .. import TabSpec, _kerning_app, tabs
from . import APP, register_tabs


def tool_for(shell: Any) -> Any:
    """The ``Tool`` of ``shell``, created on first use."""
    return _kerning_app.tool_for(shell, APP)


def _views(title: str, first: TabSpec, second: TabSpec, help: str) -> TabSpec:
    """Keep both read-only views and their filters when switching tasks."""
    from .._kerning_ui import task_page

    def build(shell: Any) -> Any:
        pages = {spec.title: spec.build(shell) for spec in (first, second)}
        _kerning_app.bind_actions(shell, tool_for(shell))
        return task_page(shell, "View", pages, help)

    return TabSpec(title, build)


def _show(
    parent: Any = None,
    *,
    package: Any = None,
    font: Any = None,
    preview: Any = None,
    consolidated: bool = False,
) -> Any:
    """Open Kerning Browser for the current font; return the shell.

    ``package``/``font`` are getters and ``preview`` a factory ``(shell, tool)``
    (tests inject them); by default the live package, Fontport font and an
    embedded control-less read-only TMetrics are used.
    """
    register_tabs()
    specs = {spec.title: spec for spec in tabs(APP)}
    specs["Pairs"] = _views(
        "Pairs",
        specs["Pairs"]._replace(title="Stored pairs"),
        specs.pop("Missing")._replace(title="Missing pairs"),
        "Browse the pairs stored in one master or find combinations without kerning.",
    )
    if consolidated:
        from .consolidated import GroupsPanel, PersistencePanel

        specs["Classes"] = _views(
            "Classes",
            specs["Classes"]._replace(title="All classes"),
            TabSpec(
                "Shared classes", lambda shell: GroupsPanel(tool_for(shell)).widget
            ),
            "Browse kerning classes or find glyphs that share a class with one glyph.",
        )
        specs["Masters"] = _views(
            "Masters",
            specs["Masters"]._replace(title="Compare masters"),
            TabSpec(
                "VFJ limits", lambda shell: PersistencePanel(tool_for(shell)).widget
            ),
            "Compare values across masters or check which pairs may change when you reopen a VFJ file.",
        )

    shell = _kerning_app.show(
        APP,
        register_tabs,
        parent=parent,
        package=package,
        font=font,
        preview=preview,
        specs=tuple(specs.values()),
    )
    set_help(
        shell.refresh_button,
        "Refresh",
        "Reads kerning again and updates Energy for the current selection. Untick exceptions before refreshing their list.",
    )
    shell.set_about(
        "Source: https://github.com/fontlabcom/fontlab-fontlabapp\n"
        "FontLab App contributors (Apache-2.0). Simon Cozens, Kern Optimizer / Energy (MIT), "
        "https://github.com/simoncozens/GlyphsScripts\n"
        "Same Kerning Groups: independent rewrite after Reza Bohloul; source licence undeclared, "
        "no original body copied. https://github.com/RezaBohloul/RezaBohloul"
    )
    return shell


def show(
    parent: Any = None,
    *,
    package: Any = None,
    font: Any = None,
    preview: Any = None,
    consolidated: bool = False,
) -> Any:
    """Open the Browser, retaining an existing consolidated owner on close refusal."""
    from .owner import open_owned

    def create() -> Any:
        return _show(
            parent,
            package=package,
            font=font,
            preview=preview,
            consolidated=consolidated,
        )

    return open_owned(create) if consolidated else create()


__all__ = ["show", "tool_for"]
