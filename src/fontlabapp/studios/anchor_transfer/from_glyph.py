# this_file: src/fontlabapp/studios/anchor_transfer/from_glyph.py
# SPDX-License-Identifier: Apache-2.0
"""From glyph tab: Copy Anchors From Glyph as a dry run, then one Undo step.

Copies the anchors of a named source glyph into the selected glyphs, master
by master: "Add and move" or "Replace all anchors", x scaled by the advance-width ratio (on by default;
both coordinates are rounded as the original reads them, then x becomes
``round(x * ratio)``), on the current master or all masters.
The source glyph itself and layers that one side lacks are skipped. Apply
writes one ``Anchor Transfer: copy anchors <subject>`` Undo step.
"""

from typing import Any

from PythonQt import QtCore, QtGui

from .._kerning_ui import SCOPE_HELP, check, combo, debounce_text, get, line_edit, row
from . import transfer
from ._panel import SCALE_HELP, AnchorPanel


class FromGlyphPanel(AnchorPanel):
    """Copy Anchors From Glyph."""

    ACTION = "Copy"
    APPLY_HELP = (
        "Copies anchors from the source into the selected glyphs in the chosen masters as one Undo step. "
        "Replace all anchors also removes anchors missing from the source. Automatic layers are skipped."
    )
    UNDO = "copy anchors"
    copy_source: tuple | None = None

    def build_controls(self, form: Any) -> None:
        refresh = self.contain(lambda: self.refresh(reselect=False))
        source = QtGui.QHBoxLayout()
        form.addLayout(source)
        self.source = row(
            self.widget,
            source,
            "Source glyph",
            line_edit(self.widget, "", "e.g. n"),
            help="Type the name of the glyph whose anchors you want to copy. "
            "The source stays unchanged even if selected.",
        )
        self.completer = QtGui.QCompleter(self.widget)
        self.completion_model = QtGui.QStringListModel(self.completer)
        self.completer.setModel(self.completion_model)
        self.completer.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
        self.completer.setFilterMode(QtCore.Qt.MatchContains)
        self.source.setCompleter(self.completer)
        self._timer = debounce_text(
            self.tool.shell, (self.source,), self.contain(self.clear), refresh
        )
        self.scope_plain = False
        self.scope = row(
            self.widget,
            source,
            "Masters",
            combo(self.widget, [], refresh),
            SCOPE_HELP,
        )
        options = QtGui.QHBoxLayout()
        form.addLayout(options)
        self.mode = row(
            self.widget,
            options,
            "Mode",
            combo(self.widget, list(transfer.MODES), refresh),
            help="Add and move keeps extra anchors in the selected glyphs. "
            "Replace all anchors removes any that the source lacks.",
        )
        self.scale = check(
            self.widget, options, transfer.SCALE_LABEL, True, refresh, help=SCALE_HELP
        )
        self.myanmar = check(
            self.widget,
            options,
            transfer.MYANMAR,
            False,
            refresh,
            help="Copies U+101D anchors to the single-bowl Myanmar family and U+1000 anchors "
            "to the double-bowl family across every master, using stored fractional positions.",
        )

    def myanmar_mode(self) -> bool:
        return bool(get(self.myanmar.isChecked))

    def source_name(self) -> str:
        return str(get(self.source.text)).strip()

    def source_glyph(self) -> Any:
        name = self.source_name()
        return (
            self.tool.package.findName(name)
            if self.tool.package is not None and name
            else None
        )

    def masters(self) -> list[str]:
        if self.myanmar_mode():
            return list(self.tool.masters)
        return self.tool.scope(get(self.scope.currentIndex) == 1)

    def target_glyphs(self) -> list[Any]:
        if not self.myanmar_mode():
            return transfer.find_glyphs(self.tool.package, self.selection_names)
        self.routes = transfer.route_names(transfer.catalog_rows())
        return transfer.find_glyphs(self.tool.package, self.routes)

    def empty_message(self) -> str:
        return "Select the glyphs to receive anchors, then press Refresh."

    def clear(self) -> None:
        super().clear()
        self.copy_source = None

    def failed(self, error: BaseException) -> None:
        super().failed(error)
        self.completion_model.setStringList([])  # the font changed: Refresh rereads it

    def refresh(self, reselect: bool = True) -> None:
        """Only an explicit/shared Refresh adopts a new Font-window selection."""
        self._timer.stop()
        if not reselect and self.tool.package is not None:
            transfer.check_source(self.tool)
        if reselect or not hasattr(self, "selection_names"):
            self._facts = None
            self.selection_names = tuple(self.tool.selected_names())
            self.completion_model.setStringList([])
        elif self.copy_source is not None:
            # An option edit must not silently adopt a changed source.
            self.require_source(*self.copy_source)
        super().refresh()

    def apply(self) -> bool:
        self._facts = None
        done = super().apply()
        if not done:
            self.completion_model.setStringList([])
        return done

    def require_source(self, name: str, expected: tuple) -> None:
        package = self.tool.shell.package()
        if package is None or package.id != self.tool.package.id:
            raise ValueError(transfer.STALE)
        glyph = package.findName(name)
        if glyph is None or transfer.glyph_snapshot(glyph, package.masters) != expected:
            raise ValueError(transfer.STALE)

    def plan(self) -> transfer.Dry | None:
        self.fill_scope(self.scope)
        if self.tool.package is not None and not get(self.completion_model.rowCount):
            self.completion_model.setStringList(transfer.catalog_names())
        manual = not self.myanmar_mode()
        for control in (self.source, self.scope, self.mode, self.scale):
            control.setEnabled(manual)
        if not manual:
            dry = super().plan()
            if dry is not None:
                sources = dict.fromkeys(self.routes.values())
                masters = self.masters()
                dry.shown = (
                    dry.shown,
                    tuple(
                        (
                            name,
                            transfer.glyph_snapshot(
                                self.tool.package.findName(name), self.tool.masters
                            ),
                        )
                        for name in sources
                    ),
                    tuple(self.routes.items()),
                    tuple(
                        (glyph.name, transfer.glyph_snapshot(glyph, masters))
                        for glyph in self.glyphs
                    ),
                )
            return dry
        if self.tool.package is not None and not self.source_name():
            self.glyphs = self.target_glyphs()
            self.subtitle.setText(
                f"Type the source glyph name to copy anchors to {super().intro()}."
                if self.glyphs
                else self.empty_message()
            )
            return None
        if self.tool.package is None:
            return super().plan()
        source = self.source_glyph()
        if source is None:
            self.subtitle.setText(f"No glyph named “{self.source_name()}”")
            return None
        masters = self.tool.package.masters
        before = self.source_name(), transfer.glyph_snapshot(source, masters)
        dry = super().plan(reuse_facts=True)
        if dry is not None:
            self.require_source(*before)
            self.copy_source = before
            dry.shown = (
                dry.shown,
                self.copy_source,
                get(self.mode.currentIndex),
                get(self.scale.isChecked),
                get(self.scope.currentIndex),
                tuple(
                    (glyph.name, transfer.glyph_snapshot(glyph, masters))
                    for glyph in self.glyphs
                ),
            )
        return dry

    def planner(self, glyphs: list[Any], masters: list[str]) -> Any:
        if self.myanmar_mode():
            return transfer.myanmar_planner(self.tool.package, self.routes)
        source = self.source_glyph()
        if source is None:
            raise ValueError(f"No glyph named “{self.source_name()}”")
        return transfer.copy_planner(
            source, bool(get(self.scale.isChecked)), get(self.mode.currentIndex) == 1
        )

    def intro(self) -> str:
        if self.myanmar_mode():
            return (
                "Copy both Myanmar bowl families across the whole font and all masters."
            )
        return f"Anchors go to {super().intro()}"

    def summary(self) -> str:
        count = self.dry.anchors
        if self.myanmar_mode():
            return f"{count} Myanmar anchor change{'s' if count != 1 else ''}"
        return f"{count} anchor change{'s' if count != 1 else ''} from {self.source_name()}"

    def undo_action(self) -> str:
        return "copy Myanmar anchors" if self.myanmar_mode() else self.UNDO


__all__ = ["FromGlyphPanel"]
