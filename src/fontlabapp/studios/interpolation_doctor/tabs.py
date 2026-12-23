# this_file: src/fontlabapp/studios/interpolation_doctor/tabs.py
# SPDX-License-Identifier: Apache-2.0
"""Interpolation Doctor tabs: Check, Fix, Node counts and Preview.

What: every tab reuses the Transform Studio ``Tab`` layout (glyph field,
Preview master, the result table). Check, Node counts and Preview only read
(their write-only controls are hidden); Check and Node counts also print the
four Scriptmix text reports into a read-only text box and select the flagged
glyphs in the Font window. Fix runs Make Compatible with its original
All masters default, the bases consent and the hinted-layer opt-in.
Why: ``__init__`` builds these through ``TAB_CLASSES``.
"""

from typing import Any

from PythonQt import QtCore, QtGui

from fontlabapp.qt.help import set_help
from fontlabapp.fontui import layer_is_hinted
from fontlabapp.core.scripting import interpolation_view_type

from .._kerning_ui import AUTO_BASES_HELP, HINTED_HELP, button, check
from ..transform_studio.native import snapshot
from ..transform_studio.session import _auto_master, _protected_note
from ..transform_studio.tabs import Tab, _combo, _get, _index, _on
from .session import Doctor, Fix, Found, _nothing_to_change, _skipped_fixes

CHECK_COLUMNS = (
    "Glyph",
    "Master",
    "Contours",
    "Nodes",
    "Anchors",
    "Components",
    "Status",
)
NODE_COLUMNS = ("Glyph", "Master", "Contours / nodes", "Masters")
FIX_COLUMNS = ("Glyph", "Master", "Item", "Now", "After", "Note")
PREVIEW_COLUMNS = ("Glyph", "Master", "Result")
CHECK_TITLES = (
    "Master compatibility",
    "Anchor names",
    "Component order",
)
CHECK_KINDS = ("masters", "anchors", "components")
WHAT = {
    "masters": "incompatible",
    "anchors": "mismatching",
    "components": "mismatching",
}
WHOLE_FONT_LABEL = "Whole font"
ONLY_BAD_LABEL = "Only mismatches"
ONLY_FLAGGED_LABEL = "Only different counts"
GHOST_LABEL = "Show second master"
READ_ONLY_NOTE = "Nothing in the font changes."
OPENING_LIMIT = 32


def _shared_button(owner: Any, attribute: str, position: int) -> Any:
    """An inherited shared button, with an order fallback for the older base."""
    button = getattr(owner, attribute, None)
    if button is not None:
        return button
    return owner.widget.findChildren(QtGui.QPushButton)[position]


def _shared_help(owner: Any) -> None:
    """Help for controls inherited from Transform Studio's tab base."""
    set_help(
        owner.glyphs_field,
        "Glyphs",
        "The glyphs this tab reads or changes. Type names separated by spaces, or use the current Font window selection.",
    )
    set_help(
        _shared_button(owner, "selection_button", 0),
        "Use font selection",
        "Puts the glyphs selected in the Font window into this tab and shows the first glyph.",
    )
    set_help(
        owner.master_box,
        "Preview master",
        "The master shown in the glyph preview and used by operations limited to one master.",
    )
    set_help(
        owner.all_masters,
        "All masters",
        "Changes the chosen glyphs in every master. Clear this to change only the preview master.",
    )
    set_help(
        owner.allow_bases,
        "Edit bases of auto glyphs anyway",
        AUTO_BASES_HELP,
    )
    set_help(
        owner.allow_hinted,
        "Edit hinted layers anyway",
        HINTED_HELP,
    )
    set_help(
        _shared_button(owner, "remove_hints_button", -1),
        "Remove PostScript hints",
        "Removes PostScript hints from the named glyphs in the preview master or all masters. Each changed layer gets its own Undo step.",
    )
    set_help(
        owner.table.view,
        "Results",
        owner.TABLE_HELP,
    )


def fix_records(fixes: list[Fix]) -> list[tuple[str, str | None, tuple[Any, ...]]]:
    out: list[tuple[str, str | None, tuple[Any, ...]]] = []
    for fix in fixes:
        if not fix.changes:
            out.append(
                (
                    fix.glyph,
                    fix.master,
                    (fix.master, "", "", "", fix.note or "no change"),
                )
            )
        for change in fix.changes:
            out.append(
                (
                    fix.glyph,
                    fix.master,
                    (fix.master, change.item, change.now, change.after, fix.note),
                )
            )
    return out


class DoctorTab(Tab):
    def guard(self, action: Any) -> Any:
        try:
            return action()
        except Exception as error:  # Keep native exceptions inside the Qt callback.
            self.studio.say(f"{self.app}: {error}")
            return False

    def use_selection(self) -> Any:
        return self.guard(super().use_selection)


class ReadTab(DoctorTab):
    """A read-only tab: hides All masters, the bases consent and the hinted-layer row."""

    BASES = False
    read_note = READ_ONLY_NOTE
    studio: Doctor

    def __init__(self, studio: Doctor) -> None:
        super().__init__(studio)
        _shared_help(self)
        self.found = None
        self.all_masters.setVisible(False)
        hints = self.layout.itemAt(self.layout.count() - 2).layout()
        for i in range(hints.count()):
            widget = hints.itemAt(i).widget()
            if widget is not None:
                widget.setVisible(False)

    def refresh(self) -> None:
        super().refresh()
        self.write_note.setText(self.read_note)

    def set_selection(self, names: list[str]) -> None:
        snapshot = self.studio.selection_snapshot
        self.targets.load(snapshot[0] if snapshot else names)
        self.selected = snapshot

    def use_selection(self) -> Any:
        def read() -> None:
            self.set_selection(self.studio.use_selection())
            if self.names():
                self.studio.show_glyph(self.names()[0])
            else:
                self.studio.say("Select glyphs first.")

        return self.guard(read)

    def report_tabs(self, labels: dict[str, str]) -> None:
        self.selected = None
        self.glyphs_field.textChanged.connect(
            lambda *_: setattr(self, "selected", None)
        )
        self.pages = QtGui.QTabWidget(self.widget)
        set_help(
            self.pages,
            "Reports",
            "Switch between the last snapshots. Press the corresponding report button to refresh one.",
        )
        self.layout.addWidget(self.pages)
        self.reports = {kind: self.text_box(label) for kind, label in labels.items()}

    def text_box(self, label: str) -> Any:
        box = QtGui.QPlainTextEdit(self.widget)
        box.setReadOnly(True)
        box.setAccessibleName("Report")
        box.setPlaceholderText(
            "Choose a report above to see details for the names in Glyphs."
        )
        set_help(
            box,
            "Report",
            "Shows the detailed text report for the chosen glyphs. You can select and copy its text.",
        )
        self.pages.addTab(box, label)
        return box

    def show_report(self, kind: str) -> str:
        self.report_box = self.reports[kind]
        self.pages.setCurrentWidget(self.report_box)
        self.report_box.clear()
        text = self.studio.report(kind, self.names(), expected=self.selected)
        self.report_box.setPlainText(text)
        return text

    def clear(self) -> None:
        self.found = None
        self.records = []
        self.table.set_rows([])

    def verified(self, read: Any) -> Found:
        try:
            if read() != self.found:
                raise ValueError("The source changed. Check or count again.")
            return self.found
        except Exception:
            self.clear()
            raise

    def select_visible(self, found: Found, what: str) -> list[str]:
        visible = {
            row.glyph_name
            for i, row in enumerate(self.table.rows)
            if self.table.proxy.mapFromSource(self.table.model.index(i, 0)).isValid()
        }
        return self.studio.select(
            [name for name in found.flagged if name in visible], what
        )

    def show_found(self, found: Found) -> Found:
        self.found = found
        self.records = found.records
        self.table.set_rows(self.records)
        return found


class CheckTab(ReadTab):
    """Masters/Anchors/Components compatibility tables plus the two text reports."""

    COLUMNS = CHECK_COLUMNS
    opening_names: list[str] | None = None
    TABLE_HELP = (
        "Compares each glyph across masters. Select a master row to see the layer "
        "and highlight the first mismatched contour in a compatibility check. Double-click to select the glyph in the Font window."
    )

    def __init__(self, studio: Doctor) -> None:
        super().__init__(studio)
        self.table.connect(
            self.table.view.doubleClicked,
            lambda index: self.guard(lambda: self.activate(index)),
        )

    def controls(self) -> None:
        top = self.line()
        self.check_box = _combo(self.widget, top, "Check", list(CHECK_TITLES))
        set_help(
            self.check_box,
            "Check",
            "Chooses whether to compare master outlines, anchor names or component order across masters.",
        )
        self.check_box.currentIndexChanged.connect(lambda *args: self.check_changed())
        self.whole_font = check(
            self.widget,
            top,
            WHOLE_FONT_LABEL,
            False,
            help="Checks every glyph in the font. Off checks only the glyph names in the field.",
        )
        self.only_bad = check(
            self.widget,
            top,
            ONLY_BAD_LABEL,
            False,
            help="Lists only glyphs whose anchor names or component order differ between masters.",
        )
        actions = self.line()
        button(
            self.widget,
            actions,
            "Check",
            lambda: self.guard(self.run_check),
            help="Compares the chosen glyphs and lists differences between their masters. Nothing in the font changes.",
        )
        button(
            self.widget,
            actions,
            "Select mismatches",
            lambda: self.guard(self.select_bad),
            help="Selects visible mismatches in the Font window if the displayed results are still current.",
        )
        button(
            self.widget,
            actions,
            "Explain incompatibility",
            lambda: self.guard(lambda: self.show_report("why")),
            help="Compares foreground layers, including extra layers, for the names in Glyphs. Whole font does not affect this report.",
        )
        button(
            self.widget,
            actions,
            "Master node report",
            lambda: self.guard(lambda: self.show_report("node")),
            help="Compares contours and nodes across masters for the names in Glyphs. Whole font does not affect this report.",
        )
        self.report_tabs({"why": "Explanation", "node": "Master nodes"})
        self.check_changed()

    def kind(self) -> str:
        return CHECK_KINDS[max(0, _index(self.check_box))]

    def check_changed(self) -> None:
        """Set the original default scope: Masters reads the selection, the others the whole font."""
        kind = self.kind()
        self.whole_font.setChecked(kind != "masters")
        self.only_bad.setVisible(kind != "masters")
        self.only_bad.setChecked(False)

    def clear(self) -> None:
        super().clear()
        self.opening_names = None
        self.read_note = READ_ONLY_NOTE
        self.write_note.setText(self.read_note)

    def _checked(self) -> Found:
        whole = _on(self.whole_font)
        self.studio.set_glyphs([] if whole else self.names())
        names = self.studio.glyphs
        if self.opening_names is not None:
            if names != self.opening_names:
                raise ValueError("The selection changed. Check again.")
            names = names[:OPENING_LIMIT]
        return self.studio.check(
            self.kind(),
            names,
            whole_font=whole,
            only_bad=_on(self.only_bad),
        )

    def run_check(self, *, opening: bool = False) -> Found:
        self.clear()
        if opening and len(self.studio.glyphs) > OPENING_LIMIT:
            self.opening_names = self.studio.glyphs
        found = self.show_found(self._checked())
        if self.opening_names is not None:
            self.read_note = (
                f"Preview of the first {OPENING_LIMIT} of {len(self.opening_names)} glyphs. "
                "Click Check to compare all selected glyphs."
            )
            self.write_note.setText(self.read_note)
            self.studio.say(f"{self.app}: {self.read_note} {found.status}")
        return found

    def select_bad(self) -> list[str]:
        return self.select_visible(self.verified(self._checked), WHAT[self.kind()])

    def activate(self, index: Any) -> list[str]:
        self.verified(self._checked)
        source = self.table.proxy.mapToSource(index)
        if not source.isValid():
            raise ValueError("Choose a visible glyph.")
        name = self.table.rows[source.row()].glyph_name
        return self.studio.select([name], "selected")

    def row_chosen(self, name: str, layer: Any = None) -> None:
        """Load the row's glyph and highlight the first mismatching contour; never writes."""
        super().row_chosen(name, layer)
        found, preview = getattr(self, "found", None), self.studio.preview
        marks = found.marks.get((name, layer), ()) if found is not None else ()
        if marks and preview is not None and hasattr(preview, "highlight"):
            preview.highlight(points=marks)


class NodeTab(ReadTab):
    """Node Statistics plus Point Counter and Point Counter (Master Layers)."""

    COLUMNS = NODE_COLUMNS
    TABLE_HELP = (
        "Shows contours and nodes for each glyph and master. The ≠ sign marks an unusual count. "
        "Select a row to see that layer."
    )

    def controls(self) -> None:
        top = self.line()
        self.whole_font = check(
            self.widget,
            top,
            WHOLE_FONT_LABEL,
            False,
            help="Counts contours and nodes for every glyph in the font. Off uses only the glyph names in the field.",
        )
        self.only_flagged = check(
            self.widget,
            top,
            ONLY_FLAGGED_LABEL,
            False,
            help="Lists only glyphs whose contour or node counts differ between masters.",
        )
        actions = self.line()
        button(
            self.widget,
            actions,
            "Count",
            lambda: self.guard(self.count),
            help="Counts contours and nodes in the chosen glyphs across all masters. Nothing in the font changes.",
        )
        button(
            self.widget,
            actions,
            "Select flagged",
            lambda: self.guard(self.select_flagged),
            help="Selects visible glyphs with different counts if the displayed results are still current.",
        )
        button(
            self.widget,
            actions,
            "Point report",
            lambda: self.guard(lambda: self.show_report("points")),
            help="Counts points and handles in each stored foreground layer for the names in Glyphs. Whole font does not affect this report.",
        )
        button(
            self.widget,
            actions,
            "Master point report",
            lambda: self.guard(lambda: self.show_report("master points")),
            help="Counts points and handles in each master layer for the names in Glyphs. Whole font does not affect this report.",
        )
        self.report_tabs({"points": "All layers", "master points": "Master layers"})

    def _counted(self) -> Found:
        whole = _on(self.whole_font)
        names = [] if whole else self.names()
        self.studio.set_glyphs(names)
        return self.studio.node_counts(
            names, whole_font=whole, only_flagged=_on(self.only_flagged)
        )

    def count(self) -> Found:
        self.clear()
        return self.show_found(self._counted())

    def select_flagged(self) -> list[str]:
        return self.select_visible(self.verified(self._counted), "flagged")


class FixTab(DoctorTab):
    """Make Compatible: Preview (no writes) and one Undo step on the chosen glyphs."""

    COLUMNS = FIX_COLUMNS
    TABLE_HELP = (
        "Lists line segments to convert and the reason for any skipped layers. "
        "Select a row to see its glyph in that master."
    )
    BASES = True  # the original panel offers "Also edit bases of automatic composites"
    studio: Doctor

    def __init__(self, studio: Doctor) -> None:
        super().__init__(studio)
        self.accepted = None
        self.write_note.setWordWrap(True)
        masters = self.layout.itemAt(1).layout()
        masters.removeWidget(self.allow_bases)
        masters.removeWidget(self.write_note)
        scope_note = QtGui.QHBoxLayout()
        scope_note.addWidget(self.allow_bases)
        scope_note.addWidget(self.write_note, 1)
        self.layout.insertLayout(2, scope_note)
        _shared_help(self)

    def controls(self) -> None:
        self.all_masters.setChecked(True)  # the original SCOPE = 1: all masters
        actions = self.line()
        button(
            self.widget,
            actions,
            "Preview",
            lambda: self.guard(self.preview_fixes),
            help="Lists the outline changes needed to make the chosen glyphs compatible. Nothing is written yet.",
        )
        write = button(
            self.widget,
            actions,
            "Make compatible",
            lambda: self.guard(self.apply_fixes),
            help="Converts lines to cubics to match other masters. Skips glyphs with locked or automatic layers. Hinted layers are skipped by default. All changes form one Undo step.",
        )
        self.targets.writes.append(write)

    def show_fixes(self, fixes: list[Fix]) -> None:
        self.records = fix_records(fixes)
        self.table.set_rows(self.records)

    def signature(self) -> tuple:
        """Check all reference masters, even for a single-master conversion."""
        facts = []
        for name in dict.fromkeys(self.names()):
            if automatic := _auto_master(self.studio.native_glyph(name)):
                facts.append((name, automatic, "automatic"))
                continue
            for master in self.studio.masters:
                layer = self.studio.layer(name, master)
                if layer is None:
                    facts.append((name, master, None))
                    continue
                if note := _protected_note(layer):
                    facts.append((name, master, layer.id, note))
                    continue
                facts.append(
                    (
                        name,
                        master,
                        layer.id,
                        layer.autoLayer,
                        layer_is_hinted(layer),
                        snapshot(layer),
                    )
                )
        return (
            self.every_master(),
            self.studio.master,
            self.hinted_allowed(),
            self.bases_allowed(),
            facts,
        )

    def verify_display(self) -> None:
        if _get(self.table.filter_box.text):
            raise ValueError("Clear the results filter before editing.")
        current = self.signature()
        if self.records and self.accepted != current:
            raise ValueError("Inputs or outlines changed. Preview the changes again.")

    def remove_hints(self) -> Any:
        def remove() -> int:
            self.verify_display()
            return super(FixTab, self).remove_hints()

        return self.guard(remove)

    def preview_fixes(self) -> list[Fix]:
        self.accepted = None
        self.enable_moves(False)
        before = self.signature()
        names = self.names()
        self.studio.set_glyphs(names)
        fixes = self.studio.plan_compatible(
            names, all_masters=self.every_master(), allow_hinted=self.hinted_allowed()
        )
        if before != self.signature():
            raise ValueError(
                "Outlines changed during preview. Preview the changes again."
            )
        self.show_fixes(fixes)
        self.accepted = before
        edits = sum(len(fix.edits) for fix in fixes if not fix.note)
        self.enable_moves(bool(edits))
        summary = (
            f"{edits} change{'s' if edits != 1 else ''} in "
            f"{len(fixes)} layer{'s' if len(fixes) != 1 else ''} checked. Nothing changed in the font."
            + _skipped_fixes(fixes)
            if edits
            else _nothing_to_change(fixes)
        )
        self.studio.say(f"{self.app}: {summary}")
        if names:
            self.studio.show_glyph(names[0])
        return fixes

    def apply_fixes(self) -> bool:
        self.verify_display()
        self.accepted = None
        names = self.names()
        self.studio.set_glyphs(names)
        done = self.studio.make_compatible(names, all_masters=self.every_master(), allow_hinted=self.hinted_allowed(),
                                           allow_bases=self.bases_allowed())  # fmt: skip
        self.show_fixes(self.studio.fixes)
        if names:
            self.studio.show_glyph(names[0])
        return done


class PreviewTab(ReadTab):
    """Interpolation Preview: a blend of two masters (or the second master) ghosted over TGlyph."""

    COLUMNS = PREVIEW_COLUMNS
    TABLE_HELP = "Select a glyph to see its blend between the two masters. The Fix master stays the same."

    def controls(self) -> None:
        between = self.line()
        self.first = _combo(self.widget, between, "Between", [])
        self.second = _combo(self.widget, between, "and", [])
        set_help(
            self.first,
            "First master",
            "The master at the start of the interpolation preview.",
        )
        set_help(
            self.second,
            "Second master",
            "The master at the end of the interpolation preview.",
        )
        position = self.line()
        self.position_label = QtGui.QLabel("Position", self.widget)
        position.addWidget(self.position_label)
        self.slider = QtGui.QSlider(self.widget)
        self.slider.setOrientation(QtCore.Qt.Horizontal)
        self.slider.setAccessibleName("Position")
        self.slider.setRange(0, 100)
        self.slider.setValue(50)
        position.addWidget(self.slider, 1)
        self.percent = QtGui.QLabel("50 %", self.widget)
        position.addWidget(self.percent)
        position_help = "At 0% you see the first master, at 100% the second. Move the slider to preview a blend."
        set_help(self.slider, "Position", position_help, label=self.position_label)
        set_help(self.percent, "Position", position_help)
        self.slider.valueChanged.connect(
            lambda *args: self.percent.setText(f"{_get(self.slider.value)} %")
        )
        self.ghost_second = check(
            self.widget,
            position,
            GHOST_LABEL,
            False,
            help="Shows the second master as the overlay instead of the interpolated outline. Nothing in the font changes.",
        )
        button(
            self.widget,
            position,
            "Show blend",
            lambda: self.guard(self.show),
            help="Shows the first chosen glyph at the interpolation position as an overlay in the glyph preview.",
        )
        self._masters: list[str] = []
        self.current = ""
        self._result: tuple | None = None
        self.view = self.studio.blend_view = interpolation_view_type()(self.widget)
        self.view.on_error = self.studio.say
        self.view.failure_cleanup = lambda message: (
            self.clear() if self.current else None
        )
        set_help(
            self.view,
            "Read-only blend",
            "Dashed lines show both masters. The filled outline shows their blend.",
        )
        self.layout.addWidget(self.view, 1)
        self.glyphs_field.textChanged.connect(lambda *_: self.guard(self.clear))
        for signal in (
            self.first.currentIndexChanged,
            self.second.currentIndexChanged,
            self.slider.valueChanged,
        ):
            signal.connect(lambda *args: self.guard(self.update))
        self.ghost_second.toggled.connect(lambda *args: self.guard(self.update))

    def refresh(self) -> None:
        super().refresh()
        masters = list(self.studio.masters)
        if masters == self._masters:
            return
        self._masters = masters
        for box, index in ((self.first, 0), (self.second, len(masters) - 1)):
            box.blockSignals(True)
            box.clear()
            box.addItems(masters)
            box.setCurrentIndex(max(0, index))
            box.blockSignals(False)

    def clear(self) -> None:
        self.current = ""
        self._result = None
        self.records = []
        self.table.set_rows([])
        self.studio.clear_overlay()

    def show(self) -> Any:
        names = self.names()
        if not names:
            raise ValueError("Type glyph names or use the font selection first.")
        self.records = [(name, None, ("", "")) for name in names]
        self.table.set_rows(self.records)
        return self.blend(names[0])

    def _options(self) -> tuple:
        return (
            self.current,
            str(_get(self.glyphs_field.text)),
            str(_get(self.first.currentText)),
            str(_get(self.second.currentText)),
            int(_get(self.slider.value)),
            _on(self.ghost_second),
        )

    def _results(self) -> tuple:
        # The painter owns mutable contours of immutable point tuples.
        paths = self.view.a, self.view.b, self.view.mix
        return tuple(tuple(map(tuple, path)) for path in paths), self.view.message

    def _check_results(self) -> None:
        if self._result is not None and self._results() != self._result:
            raise ValueError("Interpolation results changed. Show the blend again.")

    def blend(self, name: str) -> Any:
        self.current = name
        try:
            self._check_results()
            options = self._options()
            _, _, first, second, value, ghost = options
            self.percent.setText(f"{value} %")
            overlay = self.studio.blend(name, first, second, value, ghost_second=ghost)
            self._result = self._results()
            verify_geometry = self.view.before_draw

            def before_draw() -> None:
                if self._options() != options:
                    raise ValueError(
                        "Blend options changed without refresh. Show the blend again."
                    )
                self._check_results()
                verify_geometry()

            self.view.before_draw = before_draw
            return overlay
        except Exception:
            self.clear()
            raise

    def update(self) -> Any:
        return self.blend(self.current) if self.current else None

    def row_chosen(self, name: str, layer: Any = None) -> None:
        if name:
            self.guard(lambda: self.blend(name))


TAB_CLASSES = [
    ("Check", CheckTab),
    ("Fix", FixTab),
    ("Node counts", NodeTab),
    ("Preview", PreviewTab),
]
