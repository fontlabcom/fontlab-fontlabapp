# this_file: src/fontlabapp/studios/layer_manager/cleanup.py
# SPDX-License-Identifier: Apache-2.0
"""Clean-up tab: the Scriptmix "Layer Cleanup" (Scripts/Masters/) and "Empty Layers" (Scripts/Cleanup/).

Mode "Delete ticked" (Layer Cleanup): list the extra layers (masks,
backups, alternates, others) of the selected glyphs; nothing is ticked at
first; the "Tick" buttons tick every free row of a kind, or none; "Tick
row" toggles the chosen row (the shared GlyphTable has no tick boxes, so
the "Ticked" column shows the ticks; disclosed). Shown, locked and
refused layers are listed as kept and cannot be ticked. "Delete Ticked"
plans again and refuses ticks that no longer match ("The layers changed.
Check the table and tick again."). Mode "Empty layers" (Empty Layers):
list the extra layers that hold no data, then delete them. The planning
is the originals', verbatim, except that a mask embedded in its layer
(FontLab 9.2) is listed too, as "mask.<layer>", and is cleared inside the
layer. Each delete is ONE ``Layer Manager: ...``
Undo step through ``AppShell.history`` on the originals' carrier layers;
the components of deleted layers are retained (fl#7641); layers go by the
originals' ``glyph.removeLayer`` route.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import fontlabapp.core.history.glyphs as history  # noqa: PLR0402 - the package __getattr__ is native
from fontlabapp.qt.help import set_help

from .._kerning_ui import button
from ._empty import EmptyPanel
from ._modes import ModesPanel
from ._shared import (
    Modules,
    PlanTab,
    append_note,
    commit,
    hline,
    label as undo_label,
    result_dict,
    user_text,
)

masters_api = Modules("masters")
mask_api = Modules("masks")


def associated_master(name: str, masters: Sequence[str]) -> str | None:
    """The App's FontLab layer-to-master rule (the original imported it in ``kind``)."""
    return masters_api.associated_master(name, masters)


TITLE = "Layer Cleanup"
KEY = "masters_layer_cleanup"
KINDS = ("mask", "backup", "alternate", "other")
TEMP_PREFIX = "|temp|"
MAX_NAMES = 8  # glyph names shown in the subtitle


# For an embedded mask ``layer`` is a view that has the id and name of its owner.
@dataclass(frozen=True)
class Entry:
    """One extra layer. ``note`` is empty when the layer may be deleted."""

    glyph: Any
    layer: Any
    name: str
    kind: str
    contours: int
    note: str = ""


def backup_master(name: str, masters: Sequence[str]) -> str | None:
    """Resolve backup layers through the shared App rule."""

    return masters_api.backup_master(name, masters)


def kind(layer: Any, masters: Sequence[str]) -> str | None:
    """Return the kind of an extra layer, or None for a layer that is never listed."""
    name = str(layer.name)
    if layer.isMaskLayer:
        return "mask"
    if layer.isService or layer.isImgLayer or name.startswith(TEMP_PREFIX):
        return None
    if name.lower() in {str(m).lower() for m in masters}:
        return None
    if backup_master(name, masters) is not None:
        return "backup"
    if associated_master(name, masters) is not None:
        return "alternate"
    return "other"


def _contours(layer: Any) -> int:
    """Return the number of contours in the non-component shapes of ``layer``."""
    return sum(len(s.contours) for s in layer.shapes if not s.isComponent)


def survey(
    package: Any, names: Sequence[str], masters: Sequence[str], facts: Any
) -> list[Entry]:
    """List the extra layers of ``names`` in glyph order. Change nothing.

    Notes, in this order: a glyph the geometry policy refuses, a locked
    layer, the shown layer.
    """

    entries: list[Entry] = []
    for name in names:
        glyph = package.findName(name)
        if glyph is None or glyph.isNull:
            continue
        reason = history.refusal(facts, str(glyph.name), "geometry")
        active = glyph.updateActiveLayer(False)
        shown = int(active.id) if active is not None and not active.isNull else None
        for layer in glyph.layers:
            note = ""
            if reason:
                note = f"{reason} (kept)"
            elif layer.isLocked:
                note = "locked layer (kept)"
            elif layer.autoLayer:
                note = "automatic layer (kept)"
            view = mask_api.embedded(layer)
            if view is not None and not str(layer.name).startswith(TEMP_PREFIX):
                label = f"mask.{layer.name}"
                if mask_api.separate(layer) is not None:
                    label += " (embedded)"
                entries.append(Entry(glyph, view, label, "mask", _contours(view), note))
            what = kind(layer, masters)
            if what is None:
                continue
            if not note and int(layer.id) == shown:
                note = "shown layer (kept)"
            if not note and what == "mask":
                protected = mask_api.shared_reason(
                    (owner.name, owner.isLocked, owner.autoLayer)
                    for owner in glyph.layers
                    if (mask := mask_api.separate(owner)) is not None
                    and int(mask.id) == int(layer.id)
                )
                if protected:
                    note = f"{protected} (kept)"
            entries.append(
                Entry(glyph, layer, str(layer.name), what, _contours(layer), note)
            )
    return entries


def undo_layers(glyph: Any, doomed: set[int], masters: Sequence[str]) -> list[Any]:
    """Return the surviving body layers that carry the Undo step of a deletion.

    FontLab records an Undo step only for a list of layers plus their glyph;
    a glyph alone adds no step. Take the body layer of each deleted mask;
    else the first master layer that stays. ``doomed`` holds layer ids.
    Raise ValueError when no such layer is left.
    """
    found = []
    for layer in glyph.layers:
        if int(layer.id) in doomed or layer.isMaskLayer or layer.autoLayer:
            continue
        mask = mask_api.separate(layer)
        if mask is not None and int(mask.id) in doomed:
            found.append(layer)
    if not found:
        for master in masters:
            layer = glyph.findLayer(master)
            if (
                layer is not None
                and not layer.isNull
                and int(layer.id) not in doomed
                and not layer.autoLayer
            ):
                found.append(layer)
                break
    if not found:
        raise ValueError(f"'{glyph.name}' has no layer left to record the Undo step.")
    return found


def plural(count: int, word: str) -> str:
    """Return "1 layer" or "2 layers"."""
    return f"{count} {word}{'' if count == 1 else 's'}"


def delete_layers(
    tool: Any, entries: Sequence[Entry], masters: Sequence[str], title: str = TITLE
) -> dict | None:
    """The original ``delete_layers`` through ``tool.shell.history``: ONE Undo step; None when refused."""
    kept = [f"{e.glyph.name}/{e.name}: {e.note}" for e in entries if e.note]
    if kept:
        raise ValueError("Refused: " + "; ".join(kept[:3]))
    if not entries:
        return {
            "pending_updates": (),
            "pending_note": "",
            "layers": 0,
            "glyphs": 0,
            "deleted": [],
            "mismatches": [],
        }
    glyphs = list({str(e.glyph.name): e.glyph for e in entries}.values())
    whole = [e for e in entries if not mask_api.is_view(e.layer)]
    doomed = {int(e.layer.id) for e in whole}
    # An embedded mask of a layer that is deleted too goes with that layer.
    inside = [
        e
        for e in entries
        if mask_api.is_view(e.layer) and int(e.layer.id) not in doomed
    ]
    carriers = [e.layer.ownerLayer for e in inside]
    for glyph in {str(e.glyph.name): e.glyph for e in whole}.values():
        known = {int(layer.id) for layer in carriers}
        carriers += [
            layer
            for layer in undo_layers(glyph, doomed, masters)
            if int(layer.id) not in known
        ]
    retain = [
        item
        for e in [*whole, *inside]
        for shape in [*e.layer.shapes, *mask_api.embedded_shapes(e.layer)]
        for item in history.component_history(shape)
    ]
    labels = [f"{e.glyph.name}/{e.name}" for e in entries]

    def mutate() -> None:
        for entry in inside:
            mask_api.remove(entry.glyph, entry.layer)
        for entry in whole:
            entry.glyph.removeLayer(entry.layer)

    def read_back() -> list[str]:
        return [
            f"{e.glyph.name}: layer '{e.name}' is still there"
            for e in whole
            if int(e.layer.id) in {int(x.id) for x in e.glyph.layers}
        ] + [
            f"{e.glyph.name}: '{e.name}' is still there"
            for e in inside
            if mask_api.embedded(e.layer.ownerLayer) is not None
        ]

    done = commit(
        tool, title, carriers, glyphs, mutate, read_back=read_back, retain=retain
    )
    if done is None:
        return None
    return result_dict(done, layers=len(entries), glyphs=len(glyphs), deleted=labels)


class TickPanel(PlanTab):
    """Layer Cleanup: the kind Tick buttons, Tick row, the kept rows and Delete Ticked."""

    ACTION = "Delete Ticked"
    APPLY_HELP = (
        "Deletes the ticked extra layers from the selected glyphs as one Undo step. "
        "Locked and other kept layers are left unchanged."
    )
    HEADERS = ("Glyph", "Layer", "Kind", "Contours", "Ticked")
    STALE_TICKS = "The layers changed. Check the table and tick again."

    def build_controls(self, form: Any) -> None:
        self.ticks: set[tuple[int, int]] = set()
        line = hline(form)
        tick_label = text_widget(self.widget, "Tick")
        line.addWidget(tick_label)
        set_help(
            tick_label,
            "Tick layers",
            "Choose a layer kind below, or select a table row and use Tick row.",
        )
        self.kind_buttons = {
            kind_name: button(
                self.widget,
                line,
                f"All {kind_name}s",
                self.contain(lambda kind_name=kind_name: self.tick_kind(kind_name)),
                f"Ticks every removable {kind_name} layer in the selected glyphs and clears the other ticks.",
            )
            for kind_name in KINDS
        }
        self.none_button = button(
            self.widget,
            line,
            "None",
            self.contain(lambda: self.tick_kind(None)),
            "Clears every layer tick. Nothing is deleted until Delete Ticked.",
        )
        self.row_button = button(
            self.widget,
            line,
            "Tick row",
            self.contain(self.tick_row),
            "Ticks or unticks the selected table row. Locked and other kept layers cannot be ticked.",
        )

    def plan(self) -> list[Entry]:
        package = self.bound()
        if not self.names:
            raise ValueError(
                "Select glyphs in the Font window. Then press Use selection."
            )
        return survey(
            package,
            self.names,
            [str(m) for m in package.masters],
            history.scan_auto_facts(package),
        )

    @staticmethod
    def ident(entry: Entry) -> tuple[int, int]:
        layer = int(entry.layer.id)  # an embedded mask has the id of its owner
        return int(entry.glyph.id), -layer if mask_api.is_view(entry.layer) else layer

    def rows(self, items: list[Entry]) -> list[tuple]:
        return [(str(e.glyph.name), e.name, (e.name, e.kind, e.note or e.contours,
                 "yes" if self.ident(e) in self.ticks else "")) for e in items]  # fmt: skip

    def key(self, items: list[Entry]) -> Any:
        return tuple((self.ident(e), e.name, e.kind, e.contours, e.note) for e in items)

    def ticked(self) -> list[Entry]:
        return [e for e in self.items if self.ident(e) in self.ticks]

    def ready_items(self, items: list[Entry]) -> bool:
        return bool(self.ticked())

    def summary(self, items: list[Entry]) -> str:
        return f"{plural(len(items), 'extra layer')} · {len(self.ticked())} ticked for deletion"

    def clear(self) -> None:
        self.ticks.clear()
        super().clear()

    def redraw(self) -> None:
        self.ticks.clear()
        super().redraw()

    def show_ticks(self) -> None:
        index = self.grid.view.currentIndex()
        source = self.grid.proxy.mapToSource(index).row() if index.isValid() else -1
        self.grid.set_rows(self.rows(self.items))
        if source >= 0:
            self.grid.view.setCurrentIndex(
                self.grid.proxy.mapFromSource(self.grid.model.index(source, 0))
            )
        self.apply_button.setEnabled(self.ready_items(self.items))
        self.status.setText(self.summary(self.items))

    def tick_kind(self, kind_name: str | None) -> None:
        """The original's Tick buttons: tick every free row of one kind and clear the rest."""
        self.ticks = {
            self.ident(e) for e in self.items if not e.note and e.kind == kind_name
        }
        self.show_ticks()

    def tick_row(self) -> None:
        """Toggle the chosen row; a kept row cannot be ticked."""
        index = self.grid.view.currentIndex()
        if not index.isValid():
            return
        entry = self.items[self.grid.proxy.mapToSource(index).row()]
        if not entry.note:
            self.ticks ^= {self.ident(entry)}
            self.show_ticks()

    def checked(self) -> list[Entry]:
        """Match the ticks against a fresh plan; refuse when the layers changed."""
        fresh = self.plan()
        if self.key(fresh) != self.shown:
            self.redraw()
            raise ValueError(self.STALE_TICKS)
        return [e for e in fresh if self.ident(e) in self.ticks and not e.note]

    def write(self, items: list[Entry]) -> str | None:
        package = self.bound()
        result = delete_layers(self.tool, items, [str(m) for m in package.masters],
                               undo_label("delete layers", [e.glyph.name for e in items]))  # fmt: skip
        if result is None:
            return None
        self.ticks.clear()
        text = f"Deleted {plural(len(result['deleted']), 'layer')} from {plural(result['glyphs'], 'glyph')}"
        if result["mismatches"]:
            text += " · did not match the preview: " + "; ".join(
                user_text(message) for message in result["mismatches"][:5]
            )
        return append_note(text, result)


def text_widget(owner: Any, value: str) -> Any:
    from PythonQt import QtGui

    return QtGui.QLabel(value, owner)


class CleanupPanel(ModesPanel):
    MODES = (("Delete ticked", TickPanel), ("Empty layers", EmptyPanel))


__all__ = [
    "KINDS",
    "TITLE",
    "CleanupPanel",
    "Entry",
    "TickPanel",
    "delete_layers",
    "kind",
    "survey",
    "undo_layers",
]
