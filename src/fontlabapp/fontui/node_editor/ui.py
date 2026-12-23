# this_file: src/fontlabapp/fontui/node_editor/ui.py
# SPDX-License-Identifier: Apache-2.0
"""One AppShell for four node tabs, with a captured read-only TGlyph view."""

import logging

from PythonQt import QtCore, QtGui

import fontlabapp.fontui as fontui
from fontlabapp.core import linked_metrics as links
from fontlabapp.core import scripting
from fontlabapp.fontui.appshell import AppShell
from fontlabapp.fontui.lifecycle import Owned
from fontlabapp.masters.background.mask import is_view
from fontlabapp.masters.layers.writer import plural
from . import preview as overlays
from fontlabapp.studios import TabSpec
from fontlabapp.qt.help import set_help
from fontlabapp.qt.properties import value
from fontlabapp.fontui.node_editor.session import NativePlan, PerGlyphPlan, _skip_note

TITLE = "Node Editor"
OPEN_WINDOWS = []
ABOUT = """Node Editor
Credits: independent behaviour rewrite after Fernando Díaz, Reset Type Studio;
https://github.com/Reset-Type-Studio/Glyphs-Scripts (Apache-2.0 in README).
FontLab App contributors: https://github.com/fontlabcom/fontlab-fontlabapp
"""


class NodeShell(AppShell):
    """Retain a failed-close window, release the registry only after cleanup ACK."""

    def close(self):
        super().close()
        if self in OPEN_WINDOWS:
            OPEN_WINDOWS.remove(self)


class PanelOwner(Owned):
    """Embed existing task controls, owning their exact timer and signal teardown."""

    def __init__(self, shell, panel_type):
        super().__init__(shell.widget)
        self.panel = None
        shell.children.append(self)
        panel = panel_type.__new__(panel_type)
        self.panel = panel
        panel_type.__init__(panel, self.widget)
        panel.setWindowFlags(QtCore.Qt.Widget)
        self.layout.addWidget(panel)
        for name in ("close_button", "apply_button", "reload_button"):
            button = getattr(panel, name, None)
            if button is not None:
                button.setEnabled(False)
                button.setDefault(False)
                button.setAutoDefault(False)
                button.hide()

    def close(self):
        self.closed = True
        if self.panel is not None:
            timer = getattr(self.panel, "timer", None)
            if timer is not None:
                timer.stop()
                if timer.isActive():
                    raise RuntimeError(
                        "Node coordinate timer did not stop; retry Close."
                    )
            for pair in reversed(tuple(getattr(self.panel, "_connections", ()))):
                signal, slot = pair
                if signal.disconnect(slot) is False:
                    raise RuntimeError("Node control disconnect refused; retry Close.")
                self.panel._connections.remove(pair)
            self.panel.package = None
            self.panel.glyphs = []
            self.panel._closed = True
        super().close()


_LOG = logging.getLogger(__name__)


def _reread(view):
    """Drop Fontport's loaded glyphs, so the next drawing shows FontLab's nodes.

    Fontport gets no change notice from FontLab. Without this the drawing
    after Apply or Undo still has the old nodes.
    """
    font = view.model.font
    drop = getattr(font, "invalidate", None) or getattr(font, "refresh", None)
    if callable(drop):
        try:
            drop()
        except Exception as error:  # noqa: BLE001 - a script holds unfinished point edits
            _LOG.debug("Node Editor: Fontport kept its glyphs: %s", error)


class WriteTab(Owned):
    """Literal-mode controls and explicit accepted-plan lifecycle."""

    def __init__(self, shell, package, mode, preview):
        super().__init__(shell.widget)
        self.shell, self.preview_view = shell, preview
        self.session = NativePlan(package, mode)
        if mode == "current":
            row = QtGui.QHBoxLayout()
            label = QtGui.QLabel("Layers", self.widget)
            self.layers = QtGui.QComboBox(self.widget)
            self.layers.addItems(["Current layer", "All foreground layers"])
            row.addWidget(label)
            row.addWidget(self.layers)
            row.addStretch(1)
            self.layout.addLayout(row)
            set_help(
                self.layers,
                "Layers",
                "Duplicate selected on-curve nodes in the first selected layer. "
                "Across all foreground layers, the same contour and node numbers are used in each selected glyph. "
                "Check that the node order matches before applying.",
                label=label,
            )
            self.connect(self.layers.currentIndexChanged, self.change_layers)
        self.instructions = (
            "Duplicate the selected on-curve nodes with two handles at each node in the first selected layer."
            if mode == "handles"
            else "Select on-curve nodes in the first selected layer, then preview the changes."
        )
        self.details = QtGui.QLabel(self.instructions, self.widget)
        self.details.setWordWrap(True)
        self.layout.addWidget(self.details)
        self.bind()
        self.layout.addStretch(1)

    def change_layers(self, *args):
        self.session.mode = (
            "all" if value(self.layers, "currentIndex") == 1 else "current"
        )
        if self.session.dirty:
            self.discard()
        self.details.setText(self.instructions)

    def bind(self):
        self.last_error = None
        self.discard_button = QtGui.QPushButton("Discard preview", self.widget)
        set_help(
            self.discard_button,
            "Discard preview",
            "Cancel the preview so you can refresh the selection. The font stays unchanged.",
        )
        self.layout.addWidget(self.discard_button, 0, QtCore.Qt.AlignLeft)
        self.connect(self.discard_button.clicked, lambda *a: self.discard())
        self.shell.set_actions(
            self,
            refresh=self.refresh,
            preview=self.preview,
            apply=self.apply,
            ready=lambda: self.session.dirty,
        )

    def discard(self):
        self.session.discard()
        if self.preview_view is not None:
            self.preview_view.set_overlay(None)
        self.shell.set_status("Preview discarded.")

    def refresh(self):
        self.session.target()
        if self.session.dirty:
            raise ValueError("Discard the preview before refreshing.")
        _reread(self.preview_view)
        self.preview_view.refresh()
        self.shell.set_status("Selection refreshed. Preview Changes before Apply.")

    def preview(self):
        self.preview_view.set_overlay(None)
        self.details.setText(self.instructions)
        result = self.session.preview()
        before = self.session.accepted
        if not before.bound:
            self.session.discard()
            raise ValueError("Select a glyph layer before previewing nodes.")
        if not result.inserted:
            self.session.discard()
            reason = (
                "No matching nodes in the target layers."
                if result.skipped
                else "Select on-curve nodes first."
            )
            self.shell.set_status(
                f"Nothing to change. {reason}" + _skip_note(before.skipped_layers)
            )
            return
        keys = dict.fromkeys(op.layer for op in result.operations)
        changed = [before.bound[key] for key in keys]
        glyph, layer = changed[0]
        try:
            if is_view(layer):
                raise ValueError("Select the foreground layer first.")
            _reread(self.preview_view)
            self.preview_view.load(str(glyph.name), str(layer.name))
            overlay = overlays.literal(
                self.preview_view.model.data, before, result, layer.id
            )
            self.preview_view.set_overlay(overlay)
        except BaseException:
            self.session.discard()
            raise
        self.details.setText(
            f"{plural(result.inserted, 'node')} to insert, {len(result.skipped)} skipped.\n"
            + "\n".join(f"{g.name} · {layer.name}" for g, layer in changed)
        )
        self.shell.set_status(
            "Preview ready. Apply changes to the layers listed above."
            + _skip_note(before.skipped_layers)
        )

    def apply(self):
        try:
            result = self.session.apply()
        except BaseException as error:
            self.last_error = error
            raise
        self.preview_view.set_overlay(None)
        _reread(self.preview_view)
        self.preview_view.refresh()
        linked = result.get("linked", {})
        if "inserted" not in result:
            summary = f"Duplicated nodes on {plural(result['layers'], 'layer')}."
        elif result["inserted"]:
            summary = f"Inserted {plural(result['inserted'], 'node')}."
        else:
            summary = "Nothing to insert. Select nodes first."
        skipped = result.get("skipped", ())
        if skipped and ("inserted" in result or not result.get("skipped_layers")):
            count = skipped if isinstance(skipped, int) else len(skipped)
            summary += f" Skipped {count}."
        summary += _skip_note(result.get("skipped_layers", ()))
        if result.get("pending_note"):
            summary += " " + result["pending_note"]
        if result.get("undo_note"):
            summary += " " + result["undo_note"]
        if linked:
            summary += "\n" + links.result(linked)
        self.shell.set_status(summary)
        links.tooltip(self.shell.status, linked)

    def close(self):
        self.session.discard()
        super().close()


class DuplicateTab(PanelOwner):
    """The per-glyph controls embedded directly, without a secondary window."""

    def __init__(self, shell, package, preview):
        from fontlabapp.fontui.node_editor.duplicate import DuplicatePanel

        captured_id = package.id

        class BoundPanel(DuplicatePanel):
            def read_font(self):
                self.package = scripting.current_package(captured_id)
                if self.package is None:
                    raise ValueError("The captured font changed; reopen Node Editor.")
                self.package_id = captured_id
                self.masters = list(self.package.masters)
                self.current_master = self.package.master

        super().__init__(shell, BoundPanel)
        self.shell, self.preview_view = shell, preview
        self.session = PerGlyphPlan(package, self.panel)
        WriteTab.bind(self)

    discard = WriteTab.discard
    apply = WriteTab.apply

    def refresh(self):
        self.session.target()
        if self.session.dirty:
            raise ValueError("Discard the preview before refreshing.")
        self.panel.reload()
        _reread(self.preview_view)
        self.preview_view.refresh()

    def preview(self):
        self.preview_view.set_overlay(None)
        plan = self.session.preview()
        glyph, layer, edits = plan.work[0]
        try:
            _reread(self.preview_view)
            self.preview_view.load(str(glyph.name), str(layer.name))
            self.preview_view.set_overlay(
                overlays.per_glyph(self.preview_view.model.data, layer, edits)
            )
        except BaseException:
            self.session.discard()
            raise
        self.shell.set_status(self.panel.summary(plan) + ". Preview ready.")

    def close(self):
        if hasattr(self, "session"):
            self.session.discard()
        super().close()


class CoordinatesTab(PanelOwner):
    """Live coordinate and distance tables with the original guarded Copy."""

    def __init__(self, shell, package, preview):
        from fontlabapp.fontui.node_editor.coordinates import NodePanel

        super().__init__(shell, NodePanel)
        if self.panel._bound_id != package.id:
            raise ValueError("The captured font changed while opening coordinates.")
        self.preview_view, self.shell = preview, shell
        self.connect(self.panel.timer.timeout, lambda *a: self.follow())
        shell.set_actions(
            self,
            refresh=self.panel.tick,
            apply=self.panel.apply,
            ready=lambda: self.panel._snapshot_valid,
            apply_label="Copy coordinates",
        )

        def copy_help(*args):
            if value(shell.tabs, "currentWidget") is self.widget:
                set_help(shell.apply_button, "Copy coordinates", self.panel.COPY_HELP)
            else:
                set_help(
                    shell.apply_button,
                    "Apply changes",
                    "Duplicate the previewed nodes in one Undo step.",
                )

        self.connect(shell.tabs.currentChanged, copy_help)

    def follow(self):
        try:
            if value(self.shell.tabs, "currentWidget") is not self.widget:
                return
            if self.panel._snapshot_valid and self.panel.signature[0] is not None:
                name, layer, _ = self.panel.signature
                self.preview_view.load(name, layer)
        except Exception as error:  # noqa: BLE001 - contain the native timer callback
            self.panel.show_error(error)
            self.shell.set_status(str(error))


def show(parent=None):
    """Capture once, build all controls and retain any failed-close owner for retry."""
    empty = fontui._no_font_window(TITLE, scripting.current_package, parent)
    if empty is not None:
        return empty
    package = scripting.current_package()
    shell = NodeShell(
        TITLE,
        "tglyph",
        parent=parent,
        package=lambda: scripting.current_package(package.id),
    )
    OPEN_WINDOWS.append(shell)
    try:
        shell.set_about(ABOUT)
        font = fontui.current_font()
        preview = fontui.glyph_view(
            font,
            parent=shell.widget,
            layer=str(package.master),
            controls=False,
            read_only=True,
            hint_check=shell.hint_check,
        )
        shell.set_preview(preview)

        # PanelOwner registers before construction can fail; add_tab must not own it twice.
        def embedded(cls):
            owner = cls(shell, package, preview)
            return owner.widget

        shell.add_tab(TabSpec("Per glyph", lambda s: embedded(DuplicateTab)))
        for title, mode in (("Duplicate nodes", "current"), ("Two handles", "handles")):
            shell.add_tab(
                TabSpec(
                    title,
                    lambda s, m=mode: fontui._construct(
                        WriteTab, s, package, m, preview
                    ),
                )
            )
        shell.add_tab(TabSpec("Coordinates", lambda s: embedded(CoordinatesTab)))
        shell.show()
    except BaseException as error:
        fontui.cleanup_failed_window(shell, error)
        raise
    return shell
