# this_file: src/fontlabapp/fontui/outline_studios.py
# SPDX-License-Identifier: Apache-2.0
# Original MIT provenance and attribution remain in NOTICE and immutable Scriptmix records.
"""S13/S14 shell composition retaining each original native target policy."""

import importlib
from typing import Any

from PythonQt import QtCore, QtGui

import fontlabapp.fontui as fontui
from fontlabapp.core.scripting import ATTACHED_HELP, _native_id, _selection_action
from fontlabapp.qt.help import set_help
from fontlabapp.qt.polish import fit_columns
from fontlabapp.qt.properties import value
from fontlabapp.qt.widgets import _cleanup_failure
from fontlabapp.studios import TabSpec
from fontlabapp.studios.transform_studio.actions import capture
from fontlabapp.contours.panel.model import _drawing
from fontlabapp.studios.transform_studio.session import Studio
from .lifecycle import Owned
from .outline_group import group

PANELS = {
    "Transform Studio": (
        ("Transform", "transform", "TransformOutlines"),
        ("Slant", "slant", "SlantOutlines"),
        ("Smart slant", "smart_slant", "SmartPanel"),
        ("Rotate Selection", "rotate_selection", "SelectionPanel"),
        ("Reflect Horizontally", "reflect_horizontally", "SelectionPanel"),
        ("Reflect Vertically", "reflect_vertically", "SelectionPanel"),
    ),
    "Align and Nudge": (
        ("Align", "align_and_distribute", "GeometryPanel"),
        ("Superaligner", None, "ToolPanel"),
        ("Nudge", "interpolated_nudge", "ToolPanel"),
        ("Overlap", "overlap_nodes", "SelectionPanel"),
    ),
}


class OutlineTask(Owned):
    """Embed original controls and writer; the shell alone authorizes Apply."""

    def __init__(self, studio: Any, panel_class: type) -> None:
        super().__init__(studio.shell.widget)
        self.studio, self.accepted, self._panel_closed = studio, None, False
        owner = self

        class Embedded(panel_class):
            def intro(self) -> str:
                text = super().intro()
                return (
                    text if self.glyphs else text.replace("Reload selection", "Refresh")
                )

            def fill(self, plan: Any) -> None:
                self.table.setSortingEnabled(False)
                panel_class.fill(self, plan)
                masters = getattr(self, "_preview_masters", None)
                if masters is None:
                    masters = self.chosen_masters()
                self._row_masters = masters
                targets = {
                    f"{glyph.name} · {master}": (glyph, master)
                    for glyph in self.glyphs for master in masters
                }
                for row in range(int(value(self.table, "rowCount"))):
                    item = self.table.item(row, 0)
                    target = targets.get(str(value(item, "text")))
                    if target and not getattr(self, "_backgrounds", None):
                        glyph, master = target
                        layer = glyph.findLayer(master)
                        key = (glyph.name, master, _native_id(layer))
                        item.setData(QtCore.Qt.UserRole, key)
                self.table.setSortingEnabled(True)

            def apply(self) -> None:
                try:
                    owner.apply()
                except (ValueError, RuntimeError, TimeoutError) as error:
                    owner.studio.shell.set_status(str(error))

            @_selection_action()
            def apply_preset(self, angle: float) -> None:
                """Quick angle buttons: plan the angle for the live selection, then apply."""
                self.degrees.setValue(angle)
                try:
                    owner.preview()
                    if owner.accepted is not None:
                        owner.apply()
                except (ValueError, RuntimeError, TimeoutError) as error:
                    owner.studio.shell.set_status(str(error))

        self.panel_class = panel_class
        self.panel = fontui._construct(Embedded, self.widget)
        self.panel.setWindowFlags(QtCore.Qt.Widget)
        self.panel.layout().setContentsMargins(0, 0, 0, 0)
        if hasattr(self.panel, "preview"):
            self.panel.layout().insertWidget(0, self.panel.preview, 2)
        self.layout.addWidget(self.panel)
        for button in (
            self.panel.apply_button,
            self.panel.close_button,
            self.panel.reload_button,
        ):
            button.hide()
            button.setEnabled(False)
        table = self.panel.table
        hint = "Select a row to see its glyph and layer. Preview the changes before applying them."
        if getattr(self.panel, "MOVES_COMPONENTS", False):
            hint += " " + ATTACHED_HELP
        set_help(table, "Changes", hint)
        table.setSelectionMode(QtGui.QAbstractItemView.SingleSelection)
        table.setSelectionBehavior(QtGui.QAbstractItemView.SelectRows)
        table.horizontalHeader().setSectionResizeMode(QtGui.QHeaderView.Interactive)
        fit_columns(table)  # Drop the standalone panel's stretched widths.
        table.setSortingEnabled(False)
        self.connect(table.itemSelectionChanged, self.row_chosen)
        discard = QtGui.QPushButton("Discard preview", self.widget)
        self.connect(discard.clicked, lambda *args: self.discard())
        set_help(
            discard,
            "Discard preview",
            "Cancels this preview so you can refresh the selection. The font stays unchanged.",
        )
        self.layout.addWidget(discard, 0, QtCore.Qt.AlignLeft)

    def bind_actions(self, page: Any) -> None:
        self.studio.shell.set_actions(
            page,
            refresh=self.refresh,
            preview=self.preview,
            apply=self.apply,
            ready=self.ready,
            dirty=lambda: self.accepted is not None,
        )

    def signature(self) -> tuple:
        package, glyphs = self.panel.live_glyphs()
        if package is None or _native_id(package) != _native_id(self.studio.package()):
            raise ValueError("The active font changed. Reopen the studio.")
        if getattr(self.panel, "_backgrounds", None):
            raise ValueError("Select the foreground layer first.")
        chosen = self.panel._row_masters
        fields = []
        for kind, getter in (
            (QtGui.QDoubleSpinBox, "value"),
            (QtGui.QSpinBox, "value"),
            (QtGui.QComboBox, "currentIndex"),
            (QtGui.QCheckBox, "isChecked"),
        ):
            fields.extend(
                value(control, getter) for control in self.panel.findChildren(kind)
            )
        by_name = {g.name: g for g in glyphs}
        preview = getattr(self.panel, "preview_attachments", None)
        if preview is None:
            targets = ((g.name, m, None) for g in glyphs for m in chosen)
        else:
            targets = ((name, master, ids) for name, master, ids, *_ in preview[2])
        layers = []
        for name, master, ids in targets:
            glyph = by_name[name]
            layer = glyph.findLayer(master)
            if layer is None or getattr(layer, "isNull", False):
                layers.append((name, master, None))
                continue
            layers.append((
                name, master, _native_id(glyph), _native_id(layer), bool(layer.autoLayer),
                bool(layer.isLocked), _drawing(layer, ids),
            ))
        return tuple(chosen), tuple(fields), self.panel.options(), tuple(layers), preview

    @_selection_action()
    def preview(self) -> None:
        self.panel._captured = None  # Preview always reads the current selection.
        self.accepted = None
        self.studio.package()
        selected = None
        if hasattr(self.panel, "capture_layers"):
            selected = self.panel.capture_layers()
        if "selected_layers" in self.panel.options():
            self.panel._follow_selection(selected)
        self.panel.table.setSortingEnabled(False)
        self.panel.slot_error = ""
        self.panel.refresh()
        self.panel.table.setSortingEnabled(True)
        self.studio.shell.set_status(str(value(self.panel.status, "text")))
        if self.panel.slot_error:
            raise ValueError(self.panel.slot_error)
        before = self.signature()
        if before[3] and self.studio.preview is not None:
            self.studio.preview.load(*before[3][0][:2])
        if before != self.signature():
            raise ValueError("The drawing changed. Preview again.")
        if bool(value(self.panel.apply_button, "isEnabled")):
            self.accepted = before

    def ready(self) -> bool:
        return self.accepted is not None and self.signature() == self.accepted

    @_selection_action()
    def apply(self) -> None:
        if not self.ready():
            raise ValueError("Preview again after changing the selection or settings.")
        self.accepted = None
        self.panel.table.setSortingEnabled(False)
        self.panel_class.apply(self.panel)
        self.studio.shell.set_status(str(value(self.panel.status, "text")))
        if self.studio.preview is not None:
            self.studio.preview.refresh()

    def refresh(self) -> None:
        self.studio.package()
        self.panel.reload()
        self.accepted = None

    def discard(self) -> None:
        self.accepted = None
        self.studio.shell.set_status("Preview discarded. The font is unchanged.")

    def row_chosen(self) -> None:
        try:
            items = self.panel.table.selectedItems()
            if not items or self.studio.preview is None:
                return
            key = self.panel.table.item(int(value(items[0], "row")), 0).data(
                QtCore.Qt.UserRole
            )
            if key is not None:
                name, master, identity = key
                layer = self.studio.layer(name, master)
                if _native_id(layer) != identity:
                    raise ValueError("The layer changed. Preview again.")
                self.studio.preview.load(name, master)
        except (ValueError, RuntimeError) as error:
            self.studio.shell.set_status(str(error))

    def close(self) -> None:
        self.closed = True
        if not getattr(self, "_panel_closed", False) and hasattr(self, "panel"):
            if self.panel.close() is False:
                raise RuntimeError("Outline tab refused Close; retry Close.")
            self._panel_closed = True
        super().close()


@_selection_action()
def show(
    title: str,
    parent: Any = None,
    *,
    package: Any = None,
    font: Any = None,
    preview: Any = None,
    panels: Any = None,
) -> Any:
    """Open exact original tasks in one owned shell and read-only TGlyph preview."""
    specs = PANELS[title]
    shell = fontui.app_shell(title, "tglyph", parent=parent, package=package)
    try:
        studio = Studio(shell, font=capture(shell, font))
        studio.APP = title
        studio.reload()
        studio.preview = (
            preview(shell, studio)
            if preview
            else fontui.glyph_view(
                studio.font(),
                shell.widget,
                layer=studio.master,
                controls=False,
                read_only=True,
            )
        )
        if studio.preview is not None:
            shell.set_preview(studio.preview)
        selection = []
        for label, module, cls in specs:
            panel_class = (
                panels[label]
                if panels is not None
                else getattr(
                    importlib.import_module(
                        "fontlabapp.fontui."
                        + ("outline_routes." + module if module else "superaligner")
                    ),
                    cls,
                )
            )
            task = fontui._construct(OutlineTask, studio, panel_class)
            if module == "overlap_nodes":
                set_help(
                    task.panel.table,
                    "Overlap nodes",
                    "Moves a neighbouring corner onto each selected tip and aligns its handle to the master’s italic angle. Contours stay separate.",
                )
            if module is None:
                set_help(
                    task.panel.table,
                    "Superaligner",
                    "Matches contour starts and directions to the first master. A glyph stays unchanged if the match is ambiguous.",
                )
            if cls in ("SelectionPanel", "GeometryPanel") and hasattr(
                task.panel, "scope"
            ):
                set_help(
                    task.panel.scope,
                    "Masters",
                    "Use the selected layers or all masters of the listed glyphs. Each layer uses its own selection.",
                )
            if cls == "SelectionPanel" and title == "Transform Studio":
                selection.append((label, task))
                continue
            task.bind_actions(task)
            shell.add_tab(TabSpec(label, lambda owner, task=task: task))
        if title == "Transform Studio":
            shell.add_tab(
                TabSpec(
                    "Rotate & reflect",
                    lambda owner: group(
                        owner,
                        selection,
                        "Rotate selected nodes and components or flip them horizontally or vertically about their shared centre. Each layer has its own centre.",
                    ),
                )
            )
            ascenders = shell.add_tab(
                TabSpec("Ascenders", lambda owner: fontui.raise_ascender_tab(studio))
            )

            def footer_help(*args: Any) -> None:
                if value(shell.tabs, "currentWidget") == ascenders.widget:
                    set_help(
                        shell.apply_button,
                        "Raise Ascenders",
                        "Moves the listed nodes and handles. Each layer selection has its own Undo step, including repeated selections.",
                    )
                    set_help(
                        shell.refresh_button,
                        "Refresh",
                        "Clears the list. Preview Changes reads the selected layers again.",
                    )
                else:
                    set_help(
                        shell.apply_button,
                        "Apply Changes",
                        "Applies the previewed transformation to the chosen layers in one Undo step.",
                    )
                    set_help(
                        shell.refresh_button,
                        "Refresh",
                        "Reads the selected glyphs again. Discard the current preview first.",
                    )

            shell.connect(shell.tabs.currentChanged, footer_help)
            footer_help()
        shell.set_about(
            "Sources: github.com/fontlabcom/fontlab-python-scriptmix; github.com/simoncozens/GlyphsScripts.\n"
            "FontLab contributors (Apache-2.0), independent adaptations after Simon Cozens (MIT). See NOTICE."
        )
        shell.show()
    except BaseException as error:
        _cleanup_failure(shell, error)
        raise
    return shell
