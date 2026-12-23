# this_file: src/fontlabapp/studios/anchor_transfer/fonts.py
# SPDX-License-Identifier: Apache-2.0
"""Between fonts tab: Copy Anchors Between Fonts as a dry run, then one Undo step in the destination.

Every original choice, with its default: source and destination font and
layer (or "*All masters*", matched by name), "Copy from" all or selected
glyphs, "Include" all or a comma-separated list, "Position" absolute
or relative (x scaled by the advance ratio), "Same name" overwrite or
rename (default), "Rename" incoming or destination (default),
the "Suffix" (".bak") and "Use italic angle" with its angle (10°).
Refresh captures both fonts and lists every edit
``anchors.crossfont.model.copy_layer`` plans; Copy writes them through the
crossfont backend as one ``Anchor Transfer: copy anchors from <font> to
<subject>`` Undo step in the destination font. Both sides can use the same font.
"""

from typing import Any

from PythonQt import QtGui

from fontlabapp.qt.help import set_help

from .._kerning_ui import check, combo, debounce_text, get, line_edit, row, spin
from . import transfer
from ._panel import TransferPanel, show_glyph

COLUMNS = ["Glyph", "Master", "Layers", "Action", "Anchor", "Position"]
SOURCE_SCOPES = ["All glyphs", "Selected glyphs"]
ANCHOR_SCOPES = ["All anchors", "Specific anchors"]
LOCATIONS = ["Absolute", "Relative"]
COLLISIONS = ["Overwrite", "Rename"]
RENAMES = ["Incoming", "Destination"]


class FontsPanel(TransferPanel):
    """Copy Anchors Between Fonts."""

    ACTION = "Copy"
    APPLY_HELP = (
        "Copies the listed anchors to matching glyphs as one Undo step in the destination font. "
        "Missing glyphs and layers are skipped. Automatic destination layers block the copy."
    )

    def __init__(self, tool: Any) -> None:
        super().__init__(tool)
        self.ready = False  # option slots fire while the controls are built
        form = QtGui.QVBoxLayout()
        self.layout.addLayout(form)
        refresh = self.contain(self.refresh)
        source = QtGui.QHBoxLayout()
        form.addLayout(source)
        self.source_font = row(
            self.widget,
            source,
            "From",
            combo(self.widget, [], self.contain(self.font_chosen)),
            help="Choose the open font to copy anchors from. Both sides can use the same font.",
        )
        self.source_layer = row(
            self.widget,
            source,
            "Master",
            combo(self.widget, [], refresh),
            help="Choose a source master or all masters. When copying several masters, only matching names are used.",
        )
        destination = QtGui.QHBoxLayout()
        form.addLayout(destination)
        self.destination_font = row(
            self.widget,
            destination,
            "To",
            combo(self.widget, [], self.contain(self.font_chosen)),
            help="Choose the open font to receive the anchors. Only glyphs with matching names can receive them.",
        )
        self.destination_layer = row(
            self.widget,
            destination,
            "Master",
            combo(self.widget, [], refresh),
            help="Choose the destination master or all masters. Both sides must have the same number of chosen masters.",
        )
        scope = QtGui.QHBoxLayout()
        form.addLayout(scope)
        self.selected = row(
            self.widget,
            scope,
            "Copy from",
            combo(self.widget, SOURCE_SCOPES, refresh),
            help="Copy from the whole source font or only its selected glyphs. "
            "For a selection, activate the source Font window first.",
        )
        self.which = row(
            self.widget,
            scope,
            "Include",
            combo(self.widget, ANCHOR_SCOPES, refresh),
            help="Copy every source anchor or just the ones listed in Names.",
        )
        self.anchor_names = row(
            self.widget,
            form,
            "Names",
            line_edit(self.widget, "", "top, left"),
            help="List the anchor names to copy, separated by commas. This list is used only for Specific anchors.",
        )
        position = QtGui.QHBoxLayout()
        form.addLayout(position)
        self.location = row(
            self.widget,
            position,
            "Position",
            combo(self.widget, LOCATIONS, refresh),
            help="Absolute keeps source coordinates in font units. Relative scales x by advance width "
            "unless the source width is zero. Neither scales y.",
        )
        self.italic = check(
            self.widget,
            position,
            "Use italic angle",
            False,
            refresh,
            help="Shifts each copied anchor horizontally according to its height and the angle. "
            "The shift comes after width scaling.",
        )
        self.angle = spin(
            self.widget,
            0,
            20,
            10,
            suffix="°",
            slot=refresh,
            title="Italic angle",
            help="Set the slant from 0 to 20 degrees. A positive angle moves anchors above the baseline to the right.",
        )
        self.angle.setAccessibleName("Italic angle")
        self.angle.setMaximumWidth(76)
        position.addWidget(self.angle)
        conflicts = QtGui.QHBoxLayout()
        form.addLayout(conflicts)
        self.collision = row(
            self.widget,
            conflicts,
            "Same name",
            combo(self.widget, COLLISIONS, refresh),
            help="Overwrite removes the first matching destination anchor before copying. "
            "Rename keeps both anchors by adding a suffix to one name.",
        )
        self.collision.setCurrentIndex(1)
        self.rename_side = row(
            self.widget,
            conflicts,
            "Rename",
            combo(self.widget, RENAMES, refresh),
            help="Choose which anchor gets the suffix when names match. Incoming renames the copy and "
            "Destination renames the existing anchor.",
        )
        self.rename_side.setCurrentIndex(1)
        self.suffix = row(
            self.widget,
            conflicts,
            "Suffix",
            line_edit(self.widget, ".bak", ".bak"),
            help="Text added to the renamed anchor, including any dot. For example, .bak changes top to top.bak.",
        )
        self.changes(
            COLUMNS,
            "Check each anchor change and its destination coordinates in font units. "
            "Selecting a row previews the glyph only if the destination is the font shown on the right.",
        )
        self.details = QtGui.QPlainTextEdit(self.widget)
        self.details.setReadOnly(True)
        self.details.setMaximumHeight(90)
        set_help(
            self.details,
            "Copy details",
            "Select and copy the full list of missing glyphs, missing layers and width warnings.",
        )
        self.layout.addWidget(self.details)
        self.fonts: tuple = ()
        self.plan: Any = None
        self._previous = None
        self._timer = debounce_text(
            self.tool.shell,
            (self.anchor_names, self.suffix),
            self.contain(self._invalidate),
            self.contain(lambda: self.refresh(reread=False, previous=self._previous)),
        )
        self.ready = True

    # options -----------------------------------------------------------------
    def options(self) -> Any:
        """The chosen ``anchors.crossfont.model.Options``."""
        specific = (
            str(get(self.anchor_names.text))
            if get(self.which.currentIndex) == 1
            else None
        )
        return transfer.font_options(
            relative=get(self.location.currentIndex) == 1,
            italic=bool(get(self.italic.isChecked)),
            angle=int(get(self.angle.value)),
            rename=get(self.collision.currentIndex) == 1,
            rename_destination=get(self.rename_side.currentIndex) == 1,
            suffix=str(get(self.suffix.text)),
            specific=specific,
        )

    def chosen(self, box: Any) -> Any:
        index = get(box.currentIndex)
        if not 0 <= index < len(self.fonts):
            raise ValueError("A chosen font closed; refresh the font lists.")
        return self.fonts[index]

    def fill_layers(self, font_box: Any, layer_box: Any) -> None:
        keep = str(get(layer_box.currentText))
        layer_box.blockSignals(True)
        layer_box.clear()
        layer_box.addItem(transfer.ALL_MASTERS)
        index = get(font_box.currentIndex)
        masters = (
            list(self.fonts[index].masters) if 0 <= index < len(self.fonts) else []
        )
        for master in masters:
            layer_box.addItem(master)
        if keep in masters:
            layer_box.setCurrentIndex(masters.index(keep) + 1)
        layer_box.blockSignals(False)

    def fill_fonts(self) -> None:
        """Re-read the open fonts; keep each side's font while it is still open."""
        old = [self.fonts[get(b.currentIndex)].identity if 0 <= get(b.currentIndex) < len(self.fonts) else None
               for b in (self.source_font, self.destination_font)]  # fmt: skip
        self.fonts = tuple(transfer.font_rows())
        ids = [row.identity for row in self.fonts]
        for side, (box, layers) in enumerate(((self.source_font, self.source_layer),
                                              (self.destination_font, self.destination_layer))):  # fmt: skip
            box.blockSignals(True)
            box.clear()
            for font in self.fonts:
                box.addItem(transfer.font_label(font))
            default = min(side, len(ids) - 1)
            box.setCurrentIndex(ids.index(old[side]) if old[side] in ids else default)
            box.blockSignals(False)
            self.fill_layers(box, layers)

    # state -------------------------------------------------------------------
    def _invalidate(self) -> None:
        if self.plan is not None:
            self._previous = self.plan
            self.clear()

    def clear(self) -> None:
        self.plan = None
        self.details.clear()
        self.details.hide()
        self.grid.set_rows([])
        self.count.setText("")
        self.apply_button.setEnabled(False)

    def sync(self) -> None:
        """Disable Copy while a filter hides part of the checked plan."""
        plan = self.plan
        self.apply_button.setEnabled(
            plan is not None
            and bool(plan.rows)
            and not plan.problem
            and not self.filter_active()
        )

    def font_chosen(self) -> None:
        if not self.ready:
            return
        self.fill_layers(self.source_font, self.source_layer)
        self.fill_layers(self.destination_font, self.destination_layer)
        self.refresh(reread=False)

    def refresh(self, reread: bool = True, previous: Any = None) -> None:
        if not self.ready:
            return
        self._timer.stop()
        self._previous = None
        self.clear()
        if reread:
            self.fill_fonts()
        if not self.fonts:
            self.subtitle.setText("Open a font to copy anchors.")
            return
        source, destination = (
            self.chosen(self.source_font),
            self.chosen(self.destination_font),
        )
        self.subtitle.setText(
            f"{transfer.font_label(source)} → {transfer.font_label(destination)}"
        )
        self.plan = transfer.fonts_preview(
            source.identity, destination.identity, str(get(self.source_layer.currentText)),
            str(get(self.destination_layer.currentText)), get(self.selected.currentIndex) == 1, self.options(),
            previous=previous,
        )  # fmt: skip
        plan = self.plan
        self.grid.set_rows(plan.rows)
        skipped = len(plan.snapshot.skipped)
        text = (
            (
                f"{len(plan.rows)} anchor edit{'s' if len(plan.rows) != 1 else ''} in "
                f"{len(plan.names)} glyph{'s' if len(plan.names) != 1 else ''}"
            )
            if plan.rows
            else "Nothing to change."
        )
        if skipped:
            text += f" · {skipped} skipped"
        if plan.details:
            self.details.setPlainText("\n".join(plan.details))
            self.details.show()
        if plan.problem:
            text = f"Refused. {plan.problem}"
        self.count.setText(text)
        self.sync()

    def row_chosen(self, name: str, master: Any) -> None:
        """Preview the glyph only when the destination is the shown font."""
        if (
            self.plan is not None
            and self.tool.package is not None
            and self.plan.args[1] == self.tool.package.id
        ):
            show_glyph(self.tool, name, master)

    def apply(self) -> bool:
        plan = self.plan

        def write() -> bool:
            self.require_unfiltered()
            if plan is None:
                raise ValueError("Nothing to change.")
            source = next((f for f in self.fonts if f.identity == plan.args[0]), None)
            done = transfer.fonts_apply(
                self.tool, plan, (source.label if source else "") or "Untitled"
            )
            status = self.tool.status
            self.tool.reload()
            self.tool.say(status)
            return done

        return bool(self.run(write))


__all__ = [
    "ANCHOR_SCOPES",
    "COLLISIONS",
    "COLUMNS",
    "LOCATIONS",
    "RENAMES",
    "SOURCE_SCOPES",
    "FontsPanel",
]
