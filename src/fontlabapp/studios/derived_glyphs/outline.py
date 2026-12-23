# this_file: src/fontlabapp/studios/derived_glyphs/outline.py
# SPDX-License-Identifier: Apache-2.0
"""The eight outline-derived glyph tasks in one read-only TGlyph workspace."""

from typing import Any

import fontlabapp.fontui as fontui  # noqa: PLR0402 - avoid native parent fallback
from fontlabapp.core.scripting import current_package
from fontlabapp.fontui import outline_generators_backends
from fontlabapp.qt.help import set_help

from .._kerning import Tool
from .._kerning_ui import button, get
from ..transform_studio.native import snapshot
from . import APP
from .app import CREDITS, add_tasks
from .default_figures import DefaultFiguresPanel
from .effects import EffectsPanel
from .placeholders import PlaceholdersPanel
from .small_caps import SmallCapsPanel
from .sups_subs import SupsSubsPanel
from .tabular import TabularPanel
from .unicase import UnicasePanel

outline_generators = outline_generators_backends()

TITLES = ("Copies", "Default figures", "Unicase", "Placeholders", "Effects")


def glyph_preview(shell: Any, tool: Any) -> Any:
    """Bind the preview to the captured font and layer; disable all editing."""
    font = tool.font()
    if font is None:
        return None
    return fontui.glyph_view(
        font,
        shell.widget,
        layer=tool.current,
        controls=False,
        label_prefix=APP,
        hint_check=shell.hint_check,
        read_only=True,
    )


def _figure_drawing(panel: Any, name: str) -> tuple:
    """Distinguish a missing digit from one a designer added or edited after Preview."""
    glyph = panel.package.findName(name)
    if glyph is None:
        return name, None
    layers = tuple(
        (
            master,
            getattr(layer, "id", id(layer)),
            tuple(shape.id for shape in layer.shapes),
            snapshot(layer),
        )
        for master in panel.masters
        if (layer := glyph.findLayer(master)) is not None and not layer.isNull
    )
    return name, getattr(glyph, "id", getattr(glyph, "fgGlyphId", id(glyph))), layers


def signature(panel: Any, rows: Any = None) -> tuple:
    """Settings and exact source layers underlying the visible staged plan."""
    if isinstance(panel, DefaultFiguresPanel):
        drawings = tuple(
            _figure_drawing(panel, name)
            for row in (rows or ())
            if not row.note
            for name in (row.source, row.target)
        )
        return (
            panel.key,
            panel.replace_contours.isChecked(),
            panel.consented(),
            drawings,
        )
    controls = tuple(
        (name, get(getattr(panel, name).value))
        for name in ("advance", "extra", "factor", "shift", "x_scale", "y_scale")
        if hasattr(panel, name)
    )
    layers = tuple(
        (master, getattr(layer, "id", id(layer)), snapshot(layer))
        for row in (panel.rows if rows is None else rows)
        for master, layer in getattr(row, "layers", ())
    )
    return panel.key, controls, panel.consented(), layers


def _actions(panel: Any) -> dict:
    """Require explicit Preview before Apply; keep drafts across tabs and Refresh."""
    tool = panel.tool
    captured_layer = tool.current

    def chosen(name: str, layer: Any = None) -> None:
        package = panel.live()
        if tool.preview is not None and package.findName(name) is not None:
            tool.preview.load(name, layer or captured_layer)

    panel.grid.row_selected.disconnect(panel.row_chosen)
    panel.row_chosen = panel.contain(chosen)
    panel.grid.row_selected.connect(panel.row_chosen)
    panel.refresh()
    state = {"accepted": None, "baseline": signature(panel)}

    def refresh() -> None:
        if isinstance(panel, UnicasePanel):
            panel.preview_key = None
        panel.facts = None
        panel.refresh()
        state["accepted"] = None
        state["baseline"] = signature(panel)

    def preview() -> None:
        state["accepted"] = None
        if isinstance(panel, UnicasePanel):
            panel.preview()
            if panel.preview_key is not None:
                state["accepted"] = signature(panel)
            return
        _, _, fresh = panel.checked_plan()
        state["accepted"] = signature(panel, fresh)
        panel.say("Preview ready. Preview again if you change the settings.")

    def ready() -> bool:
        if state["accepted"] is None or not panel.apply_button.isEnabled():
            return False
        _, _, fresh = panel.checked_plan()
        return state["accepted"] == signature(panel, fresh)

    original_apply = panel.apply

    def apply() -> None:
        if not ready():
            raise ValueError("Preview the changes again before applying them.")
        previous = state["accepted"]
        state["accepted"] = None
        original_apply()
        if isinstance(panel, UnicasePanel) and panel.preview_key is not None:
            state["accepted"] = previous  # Declining confirmation keeps the preview.
        state["baseline"] = signature(panel)

    panel.apply = apply
    if isinstance(panel, UnicasePanel):
        panel.preview_button.hide()
    if isinstance(panel, DefaultFiguresPanel):
        panel.check_button.hide()
    button(
        panel.widget,
        panel.buttons,
        "Discard preview",
        panel.contain(refresh),
        "Clear this preview and read the glyphs again. Your settings stay as they are.",
    )
    return dict(
        refresh=refresh,
        preview=preview,
        apply=apply,
        dirty=lambda: (
            state["accepted"] is not None or signature(panel) != state["baseline"]
        ),
        ready=ready,
    )


def bind(shell: Any, tool: Any, panel: Any, title: str) -> None:
    """Add a single task, also used by Shape Generators."""
    add_tasks(shell, title, {title: panel}, _actions)


def show(
    parent: Any = None, *, package: Any = None, font: Any = None, preview: Any = None
) -> Any:
    """Open all eight tasks in the captured font."""
    getter = package or current_package
    captured = getter()
    captured_id = None if captured is None else captured.id
    captured_master = "" if captured is None else str(captured.master)

    def bound_package() -> Any:
        live = getter()
        if (None if live is None else live.id) != captured_id:
            raise ValueError("The font changed. Close and reopen Derived Glyphs.")
        return live

    shell = fontui.app_shell(APP, "tglyph", parent=parent, package=bound_package)
    try:
        tool = shell.derived_glyphs_tool = Tool(shell, APP, font=font)
        tool.reload()
        tool.current = captured_master
        captured_font = tool.font()
        tool._font = lambda: captured_font
        tool.preview = (preview or glyph_preview)(shell, tool)
        if tool.preview is not None:
            shell.set_preview(tool.preview)
        placeholders = PlaceholdersPanel(tool)
        tabular = TabularPanel(tool)
        sups = SupsSubsPanel(tool)
        small_caps = SmallCapsPanel(tool)
        add_tasks(
            shell,
            "Copies",
            {
                "Small caps": small_caps,
                "Tabular figures": tabular,
                "Sups & subs": sups,
            },
            _actions,
        )
        bind(shell, tool, DefaultFiguresPanel(tool), "Default figures")
        bind(shell, tool, UnicasePanel(tool), "Unicase")
        bind(shell, tool, placeholders, "Placeholders")
        add_tasks(
            shell,
            "Effects",
            {
                "Shadow": EffectsPanel(tool, "shadow"),
                "Outline": EffectsPanel(tool, "effect"),
            },
            _actions,
        )
        set_help(
            shell.refresh_button,
            "Refresh",
            "Check the same glyphs again. Discard the preview first if you changed settings. Use selection reads a new Font window selection.",
        )
        shell.set_about(CREDITS)
        shell.show()
    except BaseException as error:
        outline_generators.cleanup_failure(shell, error)
        raise
    return shell
