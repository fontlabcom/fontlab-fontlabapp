# this_file: src/fontlabapp/fontui/node_editor/ui.py
# SPDX-License-Identifier: Apache-2.0
"""One AppShell for four node tabs, with a captured read-only TGlyph view."""

import logging

from PythonQt import QtCore, QtGui

import fontlabapp.fontui as fontui
from fontlabapp.core import linked_metrics as links
from fontlabapp.core import scripting
from fontlabapp.fontui.appshell import AppShell
from fontlabapp.fontui.fly_page import FlyPage
from fontlabapp.fontui.lifecycle import Owned  # noqa: F401 - part of this module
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


class PanelOwner(FlyPage):
    """Show the controls of a task dialog in Fly areas; own its timer and signals.

    The dialog itself stays hidden: it keeps the plan, the guards and the
    controls' behaviour. Its status text goes to the action bar.
    """

    def __init__(self, shell, panel_type):
        super().__init__(shell.widget, say=lambda text: shell.set_status(text, self))
        self.panel = None
        self._shown_state = None
        shell.children.append(self)
        panel = panel_type.__new__(panel_type)
        self.panel = panel
        panel_type.__init__(panel, self.widget)
        panel.setWindowFlags(QtCore.Qt.Widget)
        panel.hide()
        for name in ("close_button", "apply_button", "reload_button"):
            button = getattr(panel, name, None)
            if button is not None:
                button.setEnabled(False)
                button.setDefault(False)
                button.setAutoDefault(False)
                button.hide()

    def relay(self, state):
        """Show the panel's ``state`` once: its texts belong to the areas and the bar."""
        if state != self._shown_state:
            self._shown_state = state
            self.show_state(*state)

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


class WriteTab(FlyPage):
    """Literal-mode controls and explicit accepted-plan lifecycle.

    Left: the layer scope (Duplicate nodes only). Middle: what the preview
    will change and the layers it changes. The buttons are in the action bar.
    """

    def __init__(self, shell, package, mode, preview):
        super().__init__(shell.widget, say=lambda text: shell.set_status(text, self))
        self.shell, self.preview_view = shell, preview
        self.session = NativePlan(package, mode)
        self.instructions = (
            "Duplicate the selected on-curve nodes with two handles at each node in the first selected layer."
            if mode == "handles"
            else "Select on-curve nodes in the first selected layer, then preview the changes."
        )
        if mode == "current":
            label = QtGui.QLabel("Layers", self.widget)
            self.layers = QtGui.QComboBox(self.widget)
            self.layers.addItems(["Current layer", "All foreground layers"])
            self.inputs.addWidget(label)
            self.inputs.addWidget(self.layers)
            self.inputs.addStretch(1)
            set_help(
                self.layers,
                "Layers",
                "Duplicate selected on-curve nodes in the first selected layer. "
                "Across all foreground layers, the same contour and node numbers are used in each selected glyph. "
                "Check that the node order matches before applying.",
                label=label,
            )
            self.connect(self.layers.currentIndexChanged, self.change_layers)
        self.details = QtGui.QLabel("", self.widget)
        self.details.setWordWrap(True)
        self.process.addWidget(self.details)
        self.table = self.add_table(("Glyph", "Layer"))
        set_help(self.table.view, "Layers to change", self.instructions)
        set_help(
            self.table.filter_box,
            "Filter",
            "Shows only rows containing this text. Hidden layers are still changed.",
        )
        self.clear_result()
        self.bind()
        self.say(self.instructions)

    def clear_result(self):
        self.details.setText("")
        self.details.setVisible(False)
        self.table.set_rows([])

    def change_layers(self, *args):
        self.session.mode = (
            "all" if value(self.layers, "currentIndex") == 1 else "current"
        )
        if self.session.dirty:
            self.discard()
        self.clear_result()

    def bind(self):
        self.last_error = None
        self.discard_button = QtGui.QPushButton("Discard preview", self.widget)
        set_help(
            self.discard_button,
            "Discard preview",
            "Cancel the preview so you can refresh the selection. The font stays unchanged.",
        )
        self.connect(self.discard_button.clicked, lambda *a: self.discard())
        self.shell.set_actions(
            self,
            refresh=self.refresh,
            preview=self.preview,
            apply=self.apply,
            ready=lambda: self.session.dirty,
            more=[self.discard_button],
        )

    def discard(self):
        self.session.discard()
        if self.preview_view is not None:
            self.preview_view.set_overlay(None)
        self.say("Preview discarded.")

    def refresh(self):
        self.session.target()
        if self.session.dirty:
            raise ValueError("Discard the preview before refreshing.")
        _reread(self.preview_view)
        self.preview_view.refresh()
        self.say("Selection refreshed. Preview Changes before Apply.")

    def preview(self):
        self.preview_view.set_overlay(None)
        self.clear_result()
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
            self.say(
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
            f"{plural(result.inserted, 'node')} to insert, {len(result.skipped)} skipped."
        )
        self.details.setVisible(True)
        self.table.set_rows(
            [(str(g.name), str(layer.name), (str(layer.name),)) for g, layer in changed]
        )
        self.say(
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
        self.clear_result()
        self.say(summary)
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

            def refresh(self):
                super().refresh()
                getattr(self, "on_state", lambda: None)()

            def reload(self):
                super().reload()
                getattr(self, "on_state", lambda: None)()

        super().__init__(shell, BoundPanel)
        self.shell, self.preview_view = shell, preview
        self.session = PerGlyphPlan(package, self.panel)
        self.arrange()
        self.panel.on_state = self.sync
        self.sync()
        WriteTab.bind(self)

    def arrange(self):
        """Left: the glyphs and the master scope. Middle: options and the plan."""
        panel = self.panel
        self.caption = QtGui.QLabel("Selected glyphs (0)", self.widget)
        self.names_list = QtGui.QListWidget(self.widget)
        self.names_list.setAccessibleName("Selected glyphs")
        set_help(
            self.names_list,
            "Selected glyphs",
            "The glyphs read from the font at the last Refresh. Click one to see it in the preview.",
        )
        label = QtGui.QLabel("Masters", self.widget)
        label.setBuddy(panel.scope)
        set_help(label, "Masters", "Works on the current master or on every master.")
        for widget, stretch in (
            (self.caption, 0),
            (self.names_list, 1),
            (label, 0),
            (panel.scope, 0),
            (panel.editor_layers, 0),
        ):
            self.inputs.addWidget(widget, stretch)
        panel.editor_layers.setText("Selected editor layers only")
        for widget in (panel.add_handles, panel.compatible, panel.bases):
            self.process.addWidget(widget)
        self.process.addWidget(panel.table, 1)
        self.connect(
            self.names_list.currentTextChanged,
            lambda name: self.show_glyph(str(name)) if name else None,
        )

    def show_glyph(self, name):
        try:
            _reread(self.preview_view)
            self.preview_view.load(name, str(self.panel.current_master))
        except Exception as error:  # noqa: BLE001 - contain native Qt callback failures
            self.say(f"Preview unavailable: {error}")

    def sync(self):
        """The names and the plan count of the panel's last read."""
        panel = self.panel
        names = tuple(str(glyph.name) for glyph in panel.glyphs)
        self.relay((names, str(value(panel.status, "text")) or panel.intro()))

    def show_state(self, names, text):
        self.caption.setText(f"Selected glyphs ({len(names)})")
        blocked = self.names_list.blockSignals(True)
        try:
            self.names_list.clear()
            self.names_list.addItems(list(names))
        finally:
            self.names_list.blockSignals(blocked)
        self.say(text)

    discard = WriteTab.discard
    apply = WriteTab.apply

    def clear_result(self):
        """The plan table is the panel's own: its next read replaces it."""

    def refresh(self):
        self.session.target()
        if self.session.dirty:
            raise ValueError("Discard the preview before refreshing.")
        self._shown_state = None  # say the count again after "Preview discarded."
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
        self.say(self.panel.summary(plan) + ". Preview ready.")

    def close(self):
        if hasattr(self, "session"):
            self.session.discard()
        super().close()


class CoordinatesTab(PanelOwner):
    """Live coordinate and distance tables with the original guarded Copy."""

    def __init__(self, shell, package, preview):
        from fontlabapp.fontui.node_editor.coordinates import NodePanel

        class BoundPanel(NodePanel):
            def refresh(self):
                super().refresh()
                getattr(self, "on_state", lambda: None)()

            def show_error(self, error):
                super().show_error(error)
                getattr(self, "on_state", lambda: None)()

            def apply(self):
                super().apply()
                getattr(self, "on_state", lambda: None)()

        super().__init__(shell, BoundPanel)
        if self.panel._bound_id != package.id:
            raise ValueError("The captured font changed while opening coordinates.")
        self.preview_view, self.shell = preview, shell
        self.arrange()
        self.panel.on_state = self.sync
        self.sync()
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

    def arrange(self):
        """Left: the live glyph layer. Middle: its selected nodes and distances."""
        panel = self.panel
        panel.subtitle.setWordWrap(True)
        self.inputs.addWidget(panel.subtitle)
        self.inputs.addStretch(1)
        self.process.addWidget(panel.nodes, 2)
        self.process.addWidget(QtGui.QLabel("Between consecutive selected nodes"))
        self.process.addWidget(panel.pairs, 1)

    def sync(self):
        self.relay((str(value(self.panel.status, "text")),))

    def show_state(self, text):
        self.say(text)

    def follow(self):
        try:
            if value(self.shell.tabs, "currentWidget") is not self.widget:
                return
            if self.panel._snapshot_valid and self.panel.signature[0] is not None:
                name, layer, _ = self.panel.signature
                self.preview_view.load(name, layer)
        except Exception as error:  # noqa: BLE001 - contain the native timer callback
            self.panel.show_error(error)
            self.say(str(error))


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
            shell.children.remove(owner)  # the fly registers the tab it gets
            return owner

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
