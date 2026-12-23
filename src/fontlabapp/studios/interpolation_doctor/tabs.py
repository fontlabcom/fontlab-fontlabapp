# this_file: src/fontlabapp/studios/interpolation_doctor/tabs.py
# SPDX-License-Identifier: Apache-2.0
"""Interpolation Doctor tabs: Check, Fix, Node counts and Preview.

What: every tab reuses the Transform Studio ``Tab`` layout (glyphs and masters
at the left, the results in the middle). Check, Node counts and Preview only
read, so they have no safety options. Check and Node counts also print the four
Scriptmix text reports on pages beside the results and select the flagged
glyphs in the Font window. Fix runs Make Compatible with its original
All masters default, the bases consent and the hinted-layer opt-in.
Why: ``__init__`` builds these through ``TAB_CLASSES``.
"""

from typing import Any

from PythonQt import QtCore, QtGui

from fontlabapp.qt.help import set_help
from fontlabapp.fontui import layer_is_hinted
from fontlabapp.core.scripting import interpolation_view_type

from .._kerning_ui import check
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
OPENING_LIMIT = 32
APPLY_LABEL = "Make Compatible"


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
    """A read-only tab: one master to look at and no safety options."""

    WRITES = False
    studio: Doctor

    def __init__(self, studio: Doctor) -> None:
        super().__init__(studio)
        self.found = None

    def bar_button(self, text: str, action: Any, help: str) -> Any:
        """A button for the action bar; ``set_actions`` takes it as one of ``more``."""
        made = QtGui.QPushButton(text, self.widget)
        made.clicked.connect(lambda *args: self.guard(action))
        set_help(made, text, help)
        return made

    def add_whole_font(self, layout: Any, help: str) -> None:
        self.whole_font = check(self.widget, layout, WHOLE_FONT_LABEL, False, help=help)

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
        """Put the table and the text reports on pages; the bar fills the page in front."""
        self.selected = None
        self.glyphs_field.textChanged.connect(
            lambda *_: setattr(self, "selected", None)
        )
        self.pages = QtGui.QTabWidget(self.widget)
        set_help(self.pages, "Results", self.PAGES_HELP)
        self.layout.addWidget(self.pages, 1)
        self.pages.addTab(self.table.widget, "Results")
        self.reports = {kind: self.text_box(label) for kind, label in labels.items()}

    def text_box(self, label: str) -> Any:
        box = QtGui.QPlainTextEdit(self.widget)
        box.setReadOnly(True)
        box.setAccessibleName(label)
        box.setPlaceholderText(self.REPORT_HINT)
        set_help(
            box,
            label,
            "A text report for the glyphs in the list. You can select and copy its text.",
        )
        self.pages.addTab(box, label)
        return box

    def fill_page(self, results: Any) -> Any:
        """The main action: ``results`` for the table, or the report of the page in front."""
        kinds = list(self.reports)
        front = int(_get(self.pages.currentIndex))
        return self.show_report(kinds[front - 1]) if front > 0 else results()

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
    WIDTH = 630  # one column more than the other tabs
    opening_names: list[str] | None = None
    TABLE_HELP = (
        "Compares each glyph across masters. Select a master row to see the layer "
        "and highlight the first mismatched contour in a compatibility check. Double-click to select the glyph in the Font window."
    )

    PAGES_HELP = (
        "Results lists the glyphs and masters. Explanation names the differences between foreground layers, extra layers included. "
        "Master nodes compares contours and nodes. Check fills the page in front."
    )
    REPORT_HINT = "Click Check to see this report for the glyphs in the list."

    def __init__(self, studio: Doctor) -> None:
        super().__init__(studio)
        self.table.connect(
            self.table.view.doubleClicked,
            lambda index: self.guard(lambda: self.activate(index)),
        )
        self.report_tabs({"why": "Explanation", "node": "Master nodes"})
        self.check_button = self.bar_button(
            "Check",
            lambda: self.fill_page(self.run_check),
            "Compares the masters of the chosen glyphs and fills the page in front. The text reports use the glyph list, also with Whole font on. Nothing in the font changes.",
        )
        self.select_button = self.bar_button(
            "Select Mismatches",
            self.select_bad,
            "Selects visible mismatches in the Font window if the displayed results are still current.",
        )
        studio.shell.set_actions(
            self.widget,
            refresh=studio.reload,
            more=(self.select_button, self.check_button),
            primary=self.check_button,
        )

    def scope(self, layout: Any) -> None:
        self.add_whole_font(
            layout,
            "Checks every glyph in the font. Off checks only the glyphs in the list.",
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
        self.only_bad = check(
            self.widget,
            top,
            ONLY_BAD_LABEL,
            False,
            help="Lists only glyphs whose anchor names or component order differ between masters.",
        )
        self.limit_note = QtGui.QLabel("", self.widget)
        self.limit_note.setWordWrap(True)
        self.layout.addWidget(self.limit_note)
        self.show_limit("")
        self.check_changed()

    def show_limit(self, text: str) -> None:
        """Say that the opening check read only a part of the selection."""
        self.limit_note.setText(text)
        self.limit_note.setVisible(bool(text))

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
        self.show_limit("")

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
            note = (
                f"Preview of the first {OPENING_LIMIT} of {len(self.opening_names)} glyphs. "
                "Click Check to compare all selected glyphs."
            )
            self.show_limit(note)
            self.studio.say(f"{self.app}: {note} {found.status}")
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

    def redraw(self) -> None:
        """Highlight the first mismatching contour of the shown layer; never writes."""
        studio, found = self.studio, getattr(self, "found", None)
        preview = studio.preview
        marks = found.marks.get((studio.shown, studio.master), ()) if found else ()
        if marks and preview is not None and hasattr(preview, "highlight"):
            preview.highlight(points=marks)


class NodeTab(ReadTab):
    """Node Statistics plus Point Counter and Point Counter (Master Layers)."""

    COLUMNS = NODE_COLUMNS
    TABLE_HELP = (
        "Shows contours and nodes for each glyph and master. The ≠ sign marks an unusual count. "
        "Select a row to see that layer."
    )

    PAGES_HELP = (
        "Results lists the counts. All layers counts points and handles in each stored foreground layer, "
        "Master layers in each master. Count fills the page in front."
    )
    REPORT_HINT = "Click Count to see this report for the glyphs in the list."

    def __init__(self, studio: Doctor) -> None:
        super().__init__(studio)
        self.report_tabs({"points": "All layers", "master points": "Master layers"})
        self.count_button = self.bar_button(
            "Count",
            lambda: self.fill_page(self.count),
            "Counts contours and nodes in the chosen glyphs and fills the page in front. The text reports use the glyph list, also with Whole font on. Nothing in the font changes.",
        )
        self.select_button = self.bar_button(
            "Select Flagged",
            self.select_flagged,
            "Selects visible glyphs with different counts if the displayed results are still current.",
        )
        studio.shell.set_actions(
            self.widget,
            refresh=studio.reload,
            more=(self.select_button, self.count_button),
            primary=self.count_button,
        )

    def scope(self, layout: Any) -> None:
        self.add_whole_font(
            layout,
            "Counts contours and nodes in every glyph of the font. Off counts only the glyphs in the list.",
        )

    def controls(self) -> None:
        self.only_flagged = check(
            self.widget,
            self.line(),
            ONLY_FLAGGED_LABEL,
            False,
            help="Lists only glyphs whose contour or node counts differ between masters.",
        )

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

    accepted: tuple | None = None

    def controls(self) -> None:
        self.all_masters.setChecked(True)  # the original SCOPE = 1: all masters
        self.studio.shell.set_actions(
            self.widget,
            refresh=self.studio.reload,
            preview=lambda: self.guard(self.preview_fixes),
            apply=lambda: self.guard(self.apply_fixes),
            ready=self.gate.isEnabled,
            apply_label=APPLY_LABEL,
        )

    def bar_help(self) -> tuple[str, str, str]:
        return (
            "Lists the outline changes needed to make the chosen glyphs compatible. Nothing is written yet.",
            APPLY_LABEL,
            "Converts lines to cubics to match other masters. Skips glyphs with locked or automatic layers. Hinted layers are skipped by default. All changes form one Undo step.",
        )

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

    def __init__(self, studio: Doctor) -> None:
        super().__init__(studio)
        self.show_button = self.bar_button(
            "Show Blend",
            self.show,
            "Shows the first chosen glyph at the interpolation position as an overlay in the glyph preview.",
        )
        studio.shell.set_actions(
            self.widget, refresh=studio.reload, more=(self.show_button,), primary=self.show_button
        )

    def build_inputs(self) -> None:
        super().build_inputs()
        set_help(
            self.glyph_input.view,
            "Glyphs list",
            "Click a glyph to see its blend between the two masters. The Fix master stays the same.",
        )
        # Two masters replace the one master of the other tabs.
        self.master_input.widget.setVisible(False)
        self.first = self.page.add_row(
            self.page.inputs,
            "From",
            QtGui.QComboBox(self.widget),
            "The master at the start of the interpolation preview.",
            stretch=True,
        )
        self.second = self.page.add_row(
            self.page.inputs,
            "To",
            QtGui.QComboBox(self.widget),
            "The master at the end of the interpolation preview.",
            stretch=True,
        )

    def build_table(self) -> None:
        """The glyph list and the blend show everything a table would."""

    def controls(self) -> None:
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
        self.lines.remove(position)  # the slider takes the free space
        self.ghost_second = check(
            self.widget,
            position,
            GHOST_LABEL,
            False,
            help="Shows the second master as the overlay instead of the interpolated outline. Nothing in the font changes.",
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
        self.studio.clear_overlay()

    def show(self) -> Any:
        names = self.names()
        if not names:
            raise ValueError("Type glyph names or use the font selection first.")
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
