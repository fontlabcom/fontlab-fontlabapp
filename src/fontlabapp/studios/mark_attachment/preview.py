# this_file: src/fontlabapp/studios/mark_attachment/preview.py
# SPDX-License-Identifier: Apache-2.0
"""Mark preview tab (Scriptmix Anchors · Mark Attachment Preview): read only.

Bases are glyphs with a plain anchor, marks glyphs with an ``_anchor``, on
the current master (``anchors.inspect.model.classify``, unchanged). The
anchor list holds the names X with X on the base and _X on the mark; the
first selected base is chosen by default. One panel per master draws the
base and the mark moved by ``base anchor − mark anchor``
(``attachment``), in the original ``AttachmentView``. Nothing is written.
"""

from typing import Any

from PythonQt import QtGui

from fontlabapp.core.scripting import anchors_view_types
from fontlabapp.qt.help import set_help

from .._kerning import ERRORS, Tool
from .._kerning_ui import Panel, combo, get, row
from .._tool_page import TabText
from . import _shared


class MarkPreviewPanel(Panel):
    """Mark Attachment Preview: base / mark / anchor choice and one attachment panel per master."""

    def __init__(self, tool: Tool) -> None:
        super().__init__(tool)
        self.ready = False
        self.view = anchors_view_types().AttachmentView(self.widget)
        self.view.before_draw = self.draw_guard
        self.view.setMinimumHeight(0)
        self.layout.addWidget(self.view, 1)
        set_help(
            self.view,
            "Mark attachment",
            "Shows the mark on the base in each master. The offsets are in font units. "
            "Previewing leaves both glyphs unchanged.",
        )
        line = self.page.inputs
        self.base = row(
            self.widget,
            line,
            "Base",
            combo(self.widget, [], self.keep(self.pair_changed)),
            "Choose the glyph that carries the mark. The list includes glyphs with a base anchor "
            "on the current master.",
        )
        self.mark = row(
            self.widget,
            line,
            "Mark",
            combo(self.widget, [], self.keep(self.pair_changed)),
            "Choose the mark to place on the base. Its anchor name must start with an underscore, "
            "as in _top.",
        )
        self.family = row(
            self.widget,
            line,
            "Anchor",
            combo(self.widget, [], self.keep(self.draw)),
            "Choose a pair shared by the two glyphs on the current master. "
            "The preview lines up the two anchors in each master.",
        )
        line.addStretch(1)
        self.status = TabText(tool.shell, self.widget)
        self.bases: list[str] = []
        self.marks: list[str] = []
        self.offsets: dict[str, Any] = {}
        self.source: Any = None
        self.source_choices = ("", "", "")
        self.source_package_id: Any = None
        self.source_master = ""
        self.stale_reason = ""
        self.ready = True

    def keep(self, slot: Any) -> Any:
        def guarded(*args: Any) -> Any:
            if not self.ready:
                return None
            try:
                return slot()
            except ERRORS as error:
                if not self.stale_reason:
                    self.invalidate(error)
                self.tool.say(f"{self.tool.app}: {error}")
                return None

        return guarded

    def clear(self) -> None:
        self.bases, self.marks, self.offsets = [], [], {}
        self.source = None
        self.source_choices = ("", "", "")
        self.source_package_id, self.source_master, self.stale_reason = None, "", ""
        for box in (self.base, self.mark, self.family):
            box.blockSignals(True)
            box.clear()
            box.blockSignals(False)
        self.view.set_panels([])
        self.status.setText("")

    @staticmethod
    def choices(box: Any, items: list[str], chosen: str = "") -> None:
        box.blockSignals(True)
        box.clear()
        for item in items:
            box.addItem(item)
        if chosen in items:
            box.setCurrentIndex(items.index(chosen))
        box.blockSignals(False)

    def refresh(self) -> None:
        """Re-read bases and marks on the current master; keep the chosen pair when it still exists."""
        old = (get(self.base.currentText), get(self.mark.currentText))
        self.clear()
        tool = self.tool
        if tool.package is None:
            self.subtitle.setText("Open a font first.")
            return
        api = _shared.backends().inspect
        self.bases, self.marks = api.classify(
            tool.package, api.font_glyph_names(), tool.current
        )
        selected = tool.selected_names()
        for box, items, previous, selected_default in (
            (self.base, self.bases, old[0], True),
            (self.mark, self.marks, old[1], False),
        ):
            chosen = (
                previous
                if previous in items
                else next((name for name in selected if name in items), "")
                if selected_default
                else ""
            )
            self.choices(box, items, chosen)
        self.pair_changed()

    def source_values(self, package: Any, choices: tuple[str, str, str]) -> tuple:
        """Check the drawn pair and raw attachment points. Refresh owns the catalogue."""
        api = _shared.backends().inspect
        base, mark, family = choices
        names = list(dict.fromkeys(name for name in (base, mark) if name))
        anchors, outlines = api.source_values(package, names, self.tool.masters, names)
        if not family:
            return outlines, ()
        targets = {(base, family), (mark, "_" + family)}
        points = []
        for name, layers in anchors:
            for master, layer in layers:
                if layer is None:
                    continue
                _, pins = layer
                points.extend(
                    (name, master, pin) for pin in pins if (name, pin[0]) in targets
                )
        return outlines, tuple(points)

    def selected_pair(self) -> tuple[str, str, str]:
        return (
            get(self.base.currentText),
            get(self.mark.currentText),
            get(self.family.currentText),
        )

    def draw_guard(self) -> None:
        """Check the displayed pair before painting, including silent selector changes."""
        if self.view.panels:
            self.check_source(painting=True)

    def check_source(self, *, painting: bool = False) -> None:
        """Refuse a selector action or repaint when the previous drawing became stale."""
        if self.stale_reason:
            raise ValueError(self.stale_reason)
        if self.source is None:
            return
        try:
            package = self.tool.shell.package()
            if package is None or bool(getattr(package, "isNull", False)):
                raise ValueError("The original font is closed; reopen this tool.")
            if package.id != self.source_package_id:
                raise ValueError("The original font changed. Press Refresh.")
            if str(package.master) != self.source_master:
                raise ValueError("The active master changed. Press Refresh.")
            if [str(name) for name in package.masters] != self.tool.masters:
                raise ValueError("The masters changed. Press Refresh.")
            if painting and self.selected_pair() != self.source_choices:
                raise ValueError("The displayed pair changed. Press Refresh.")
            if self.source_values(package, self.source_choices) != self.source:
                raise ValueError("Anchor or outline source changed. Press Refresh.")
        except ERRORS as error:
            self.invalidate(error)
            raise

    def invalidate(self, error: Exception) -> None:
        """Discard the old drawing if either the displayed or incoming pair fails."""
        self.view.set_panels([])
        self.offsets = {}
        self.source = None
        self.source_choices = ("", "", "")
        self.stale_reason = str(error)
        self.status.setText(self.stale_reason)

    def pair_changed(self) -> None:
        """The anchor names both glyphs share; keep the previous one when present."""
        self.check_source()
        api, tool = _shared.backends().inspect, self.tool
        base = api.attachment_layer_of(
            tool.package, get(self.base.currentText), tool.current
        )
        mark = api.attachment_layer_of(
            tool.package, get(self.mark.currentText), tool.current
        )
        common = (
            api.families(base, mark) if base is not None and mark is not None else []
        )
        self.choices(self.family, common, get(self.family.currentText))
        self.draw()

    def draw(self) -> None:
        """The original ``refresh``: one panel per master with a base layer; read only."""
        self.check_source()
        api, tool = _shared.backends().inspect, self.tool
        layer_of, attachment, glyph_path, anchor_points = (
            api.attachment_layer_of, api.attachment, api.glyph_path, api.anchor_points)  # fmt: skip
        choices = self.selected_pair()
        base_name, mark_name, family = choices
        before = self.source_values(tool.package, choices)
        self.subtitle.setText(
            f"{mark_name} on {base_name} with {family} / _{family} · {_shared.plural(len(self.bases), 'base')}, "
            f"{_shared.plural(len(self.marks), 'mark')}"
            if family
            else "Choose a base and a mark with matching anchors, such as top and _top."
        )
        (panels, self.offsets, missing_layers) = ([], {}, [])
        for master in tool.masters:
            base = layer_of(tool.package, base_name, master)
            mark = layer_of(tool.package, mark_name, master)
            if base is None or mark is None:
                missing_layers.append(master)
            if base is None:
                continue
            offset = (
                attachment(base, mark, family) if mark is not None and family else None
            )
            self.offsets[master] = offset
            mark_path = None
            point = None
            if offset is not None:
                mark_path = QtGui.QTransform(1, 0, 0, 1, offset[0], offset[1]).map(
                    glyph_path(mark)
                )
                point = anchor_points(base)[family]
            note = (
                f"offset {offset[0]}, {offset[1]}"
                if offset is not None
                else "no matching anchors"
            )
            panels.append(
                (master, glyph_path(base), mark_path, point, base.advanceWidth, note)
            )
        self.source_choices = choices
        self.source = before
        self.source_package_id = tool.package.id
        self.source_master = tool.current
        self.view.set_panels(panels)
        missing = [
            master
            for master, offset in self.offsets.items()
            if offset is None and master not in missing_layers
        ]
        notes = []
        if missing_layers:
            notes.append(f"Missing glyph layers on {', '.join(missing_layers)}")
        if family and missing:
            notes.append(f"Missing anchors on {', '.join(missing)}")
        if family and not notes:
            notes.append("Mark offset = base anchor − mark anchor")
        self.status.setText(" · ".join(notes))
        if tool.preview is not None and base_name:
            tool.preview.set_text(
                f"/{base_name}/{mark_name}" if mark_name else f"/{base_name}"
            )


__all__ = ["MarkPreviewPanel"]
