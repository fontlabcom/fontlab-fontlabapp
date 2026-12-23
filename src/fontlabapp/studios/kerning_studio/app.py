# this_file: src/fontlabapp/studios/kerning_studio/app.py
# SPDX-License-Identifier: Apache-2.0
"""Kerning Studio window assembly: shell, shared ``Studio`` state and TMetrics preview."""

from typing import Any

import fontlabapp.fontui as fontui
from fontlabapp.core.scripting import current_package
from fontlabapp.studios import tabs
from fontlabapp.qt.help import set_help
from fontlabapp.qt.properties import value

from . import APP
from .session import Studio


def studio_for(shell: Any) -> Studio:
    """The ``Studio`` state of ``shell``, created on first use."""
    studio = getattr(shell, "kerning_studio", None)
    if studio is None:
        studio = shell.kerning_studio = Studio(shell)
    return studio


def show(
    parent: Any = None,
    *,
    package: Any = None,
    font: Any = None,
    preview: Any = None,
    consolidated: bool = False,
) -> Any:
    """Open Kerning Studio for the current font; return the shell.

    ``package``/``font`` are getters and ``preview`` a factory ``(shell, studio)``
    (tests inject them); by default the live package, Fontport font and an
    embedded control-less TMetrics are used.
    """
    shell = fontui.app_shell(APP, "tmetrics", parent=parent, package=package)
    try:
        from fontlabapp.studios._kerning_app import capture_source
        from .staged import StagedStudio

        bound = capture_source(package or current_package)
        captured_font = (font or fontui.current_font)()
        shell._package = bound
        studio = shell.kerning_studio = (StagedStudio if consolidated else Studio)(
            shell, font=lambda: captured_font
        )
        studio.preview = (preview or _metrics_preview)(shell, studio)
        if studio.preview is not None:
            shell.set_preview(studio.preview)
        for spec in tabs(APP):
            if not consolidated or spec.title in ("Glyph pairs", "Tighten"):
                shell.add_tab(spec)
        if consolidated:
            from fontlabapp.studios import TabSpec, _kerning_app
            from fontlabapp.studios._kerning_ui import (
                follow_apply_help,
                task_page,
            )
            from fontlabapp.studios.kerning_batch.punctuation import PunctuationPanel
            from .pairs import PairEditorPanel
            from .current_pair import CurrentPairPanel
            from .selected_delete import DeletePanel
            from .selected_steal import StealPanel

            tool = _kerning_app.tool_for(shell, APP)
            tool._font = lambda: captured_font
            tool.preview = studio.preview

            def selection(owner: Any) -> Any:
                return task_page(
                    owner,
                    "Action",
                    {
                        "Kern to max": CurrentPairPanel(tool).widget,
                        "Delete pairs": DeletePanel(tool).widget,
                        "Match next pair": StealPanel(tool).widget,
                    },
                    "Choose how to kern consecutive glyphs in a Glyph window. Preview the selected pairs before applying the change.",
                )

            def editor(owner: Any) -> Any:
                from fontlabapp.studios._kerning import Tool
                from fontlabapp.studios.kerning_proof.pairs import PairsPanel
                from fontlabapp.studios.kerning_proof.tabs import (
                    SymmetryPanel,
                    TextPanel,
                )

                proof = Tool(owner, APP, font=studio.font)
                proof.reload()
                text = "".join(f"/{name}" for name in studio.selection)
                panels = owner.kerning_proof_tabs = {
                    "Pairs": PairsPanel(proof, text),
                    "Text": TextPanel(proof, text),
                    "Symmetry": SymmetryPanel(proof),
                }
                proof.preview = studio.preview
                return task_page(
                    owner,
                    "Task",
                    {
                        "Edit pairs": PairEditorPanel(tool).widget,
                        "Pairs from text": panels["Pairs"].widget,
                        "Text proof": panels["Text"].widget,
                        "Symmetry": panels["Symmetry"].widget,
                    },
                    "Edit master values, set or adjust ticked pairs, proof a master or compare reversed pairs.",
                )

            shell.add_tab(TabSpec("Selection", selection))
            shell.add_tab(TabSpec("Pair Editor", editor))
            shell.add_tab(
                TabSpec("Punctuation", lambda owner: PunctuationPanel(tool).widget)
            )
            _kerning_app.bind_actions(shell, tool)
            follow_apply_help(shell)
            tool.reload()
        for view in studio.views:
            from fontlabapp.studios._kerning_ui import bar_button

            panel = view.__self__
            if consolidated:
                discard = bar_button(
                    panel.widget,
                    "Discard preview",
                    studio.discard,
                    help="Drops the last proposed pair or gap change and reloads kerning from the font.",
                )
                shell.set_actions(
                    panel.widget,
                    refresh=studio.reload,
                    preview=studio.preview_changes,
                    apply=studio.apply_changes,
                    ready=studio.ready,
                    dirty=lambda: studio.accepted is not None,
                    more=[
                        *panel.bar_more,
                        (discard, lambda: studio.accepted is not None),
                    ],
                )
            else:
                shell.set_actions(
                    panel.widget,
                    refresh=studio.reload,
                    more=panel.bar_more,
                    primary=None,
                )
        shell.set_about(
            "Kerning Studio — FontLab App contributors (Apache-2.0)\n"
            "Source: https://github.com/fontlabcom/fontlab-fontlabapp\n"
            "Alex Slobzheninov: Kern To Max, Delete Pair, Steal Kerning (Apache-2.0).\n"
            "https://github.com/slobzheninov/Glyphs-Scripts\n"
            "Symmetry: independent implementation after Vassil Kateliev / Karandash Type Foundry, Science Gothic.\n"
            "Punctuation: independent MIT rewrite after Simon Cozens. https://github.com/simoncozens/GlyphsScripts"
        )
        studio.reload()
        if studio.snapshot is not None and not studio.status:
            first = studio.views[0].__self__
            studio.say(
                "Choose a pair to see its kerning in each master."
                if first.pairs
                else first.empty_hint()
            )
        proof_widgets = {
            p.widget for p in getattr(shell, "kerning_proof_tabs", {}).values()
        }
        for widget, actions in shell._actions.items():
            if widget not in proof_widgets:
                actions["refresh"] = lambda: _refresh(shell, studio)
        before = len(shell.connections)
        try:
            attached = fontui.follow_history(shell, lambda: _refresh(shell, studio))
            note = (
                ""
                if attached == 2
                else "After Undo or Redo, use Refresh to see the latest kerning."
            )
        except Exception as error:  # noqa: BLE001 - preserve a usable manual Refresh
            attached = len(shell.connections) - before
            note = f"After Undo or Redo, use Refresh to see the latest kerning. {error}"
        shell._history_connections = attached
        if note and studio.snapshot is not None:
            for index in range(value(shell.tabs, "count")):  # each tab has its own text
                shell.set_status(note, shell.tabs.widget(index))
        set_help(
            shell.refresh_button,
            "Refresh",
            "Reads kerning again in the same font. Keeps your fields and clears previews, so check the values again before applying.",
        )
        set_help(
            shell.preview_button,
            "Preview Changes",
            "Checks the current task or shows the last proposed pair or gap change. Leaves the font unchanged.",
        )
        if studio.current and studio.preview is not None:
            studio.preview.set_layer(studio.current)
            if studio.selection:
                studio.preview.set_text("/" + "/".join(studio.selection))
        shell.show()
    except BaseException:
        shell.close()
        raise
    return shell


def _refresh(shell: Any, studio: Studio) -> None:
    """Follow history on the captured target; never write or recapture selection."""
    if shell.closed:
        return
    tool = getattr(shell, "kerning_tool", None)
    if hasattr(studio, "accepted"):
        studio.accepted = None
    try:
        if tool is not None:
            from .pairs import PairEditorPanel

            panels = shell.kerning_proof_tabs
            pairs = panels["Pairs"]
            keep_ticks = pairs.ticked(visible_only=False)
            pairs.clear()
            panels["Text"].clear()
            with panels["Symmetry"].speaking():
                panels["Symmetry"].discard()
            for view in tool.views:
                panel = view.__self__
                if isinstance(panel, PairEditorPanel):
                    panel.invalidate_history()
        if not studio.reload(preserve=True):
            raise ValueError(studio.status)
        if tool is not None:
            tool.package, tool.masters, tool.current = (
                shell.package(),
                list(studio.masters),
                studio.master,
            )
            for view in tool.views:
                panel = view.__self__
                if panel.master_input is not None:
                    panel.follow_masters()
                with panel.speaking():
                    panel.refresh()
            pairs.contain(pairs.refresh)(keep_ticks)
            text = panels["Text"]
            text.contain(lambda: text.refresh(update_preview=text.widget.isVisible()))()
            # A derived punctuation plan needs an explicit Preview after history.
            from fontlabapp.studios.kerning_batch.punctuation import PunctuationPanel

            for view in tool.views:
                panel = view.__self__
                if isinstance(panel, PunctuationPanel):
                    panel.snapshot, panel.edits = None, {}
                    panel.update_footer()
        refresh = getattr(studio.preview, "refresh", None)
        if callable(refresh):
            refresh()
        studio.say(
            "Kerning refreshed. Your entries are intact. Preview changes again before applying."
        )
    except Exception as error:  # noqa: BLE001 - never escape a native history callback
        studio.snapshot = None
        if tool is not None:
            tool.package = None
            for view in tool.views:
                panel = view.__self__
                if isinstance(panel, PairEditorPanel):
                    panel.invalidate_history()
                else:
                    try:
                        view()
                    except Exception:
                        pass  # keep the original refresh failure visible
        studio.say(
            f"Could not refresh kerning. {error} Check the font and use Refresh."
        )


def _metrics_preview(shell: Any, studio: Studio) -> Any:
    font = studio.font()
    if font is None:
        return None
    return fontui.metrics_preview(
        font, shell.widget, controls=False, hint_check=shell.hint_check, read_only=True
    )


__all__ = ["show", "studio_for"]
