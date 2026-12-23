# this_file: src/fontlabapp/fontui/outline_compatibility.py
# SPDX-License-Identifier: Apache-2.0
"""Contour order, exact cubic promotion and node counts in one captured-font shell."""

from typing import Any

from PythonQt import QtCore, QtGui

import fontlabapp.fontui as fontui
from fontlabapp.core import scripting
from fontlabapp.proof.inspectors import model as readers
from fontlabapp.proof.inspectors.views import OrderView
from fontlabapp.qt.widgets import _cleanup_failure
from fontlabapp.qt.help import set_help
from fontlabapp.qt.polish import fit_columns
from fontlabapp.qt.properties import value
from fontlabapp.studios import TabSpec
from fontlabapp.studios.outline_doctor.model import Check
from fontlabapp.studios.outline_doctor.session import Doctor
from fontlabapp.fontui.outline_compatibility_routes import compatible

from .fly_page import FlyPage
from .outline_editing import OperationTab, native_check


_ORDER_VIEW_HEIGHT = 200  # least height of the master drawings, px


class ReadTab(FlyPage):
    """Read the captured font; select only flags from the exact displayed snapshot.

    Left: the glyphs and the scope. Middle: the table and, for contour order,
    one drawing for each master. The buttons are in the action bar.
    """

    def __init__(self, shell: Any, studio: Doctor, mode: str, selection: Any):
        super().__init__(shell.widget, say=lambda text: shell.set_status(text, self))
        self.shell, self.studio, self.mode = shell, studio, mode
        self.selection = selection
        self.names = ()
        self.accepted = None
        self.flagged = []
        self.caption = QtGui.QLabel("Selected glyphs (0)", self.widget)
        self.glyph = QtGui.QListWidget(self.widget)
        self.glyph.setUniformItemSizes(True)
        self.glyph.setAccessibleName("Glyph")
        self.whole = QtGui.QCheckBox("Whole font", self.widget)
        self.only_flagged = QtGui.QCheckBox("Show flagged glyphs only", self.widget)
        for widget, stretch in (
            (self.caption, 0),
            (self.glyph, 1),
            (self.whole, 0),
            (self.only_flagged, 0),
        ):
            self.inputs.addWidget(widget, stretch)
        set_help(
            self.glyph,
            "Glyph",
            "The selected glyphs. Click one to list its contour order, start points "
            "and directions in every master."
            if mode == "order"
            else "The selected glyphs that are compared. Click one to see it in the preview.",
        )
        set_help(
            self.whole,
            "Whole font",
            "Compares the node counts of every glyph in the font, not only the selected glyphs.",
        )
        set_help(
            self.only_flagged,
            "Show flagged glyphs only",
            "Lists only glyphs whose contour or node counts differ between masters.",
        )
        self.whole.setVisible(mode == "statistics")
        self.only_flagged.setVisible(mode == "statistics")
        headers = (
            ("Glyph", "Master", "Contour", "X", "Y", "Direction", "Nodes")
            if mode == "order"
            else ("Glyph", "Master", "Contours", "Nodes", "Status")
        )
        self.table = self.add_table(headers, self.row_selected)
        if mode == "order":
            for column, title in enumerate(("Start X", "Start Y"), 3):
                self.table.model.setHeaderData(
                    column, QtCore.Qt.Horizontal, title, QtCore.Qt.ToolTipRole
                )
            self.view = OrderView(self.widget)
            self.view.report = self.say
            self.view.before_draw = self.ensure_current
            # Half each: the drawings may get smaller, so the table keeps rows.
            self.view.setMinimumHeight(_ORDER_VIEW_HEIGHT)
            self.process.addWidget(self.view, 1)
            self.table.view.setColumnHidden(0, True)  # one glyph: the list names it
            help_text = (
                "Lists each contour of each master. In the drawings the dot is the "
                "start node, the number is the contour order and the arrow is the "
                "direction of the first segment."
            )
            set_help(self.table.view, "Contour order", help_text)
        else:
            help_text = (
                "Counts contours and nodes in every master. Matching counts alone "
                "do not prove matching contour structure."
            )
            set_help(self.table.view, "Node statistics", help_text)
        shell.set_actions(
            self,
            refresh=self.refresh,
            apply=self.select_flagged if mode == "statistics" else None,
            ready=lambda: self.accepted is not None and bool(self.flagged),
            apply_label="Select Flagged",
            primary="apply" if mode == "statistics" else "refresh",
        )
        for signal in (self.whole.toggled, self.only_flagged.toggled):
            self.connect(signal, lambda *args: self.guard_refresh())
        self.connect(self.glyph.currentRowChanged, lambda *args: self.glyph_chosen())

    def glyph_name(self) -> str:
        """The highlighted glyph of the list, or ``""``."""
        item = self.glyph.currentItem()
        return "" if item is None else str(value(item, "text"))

    def glyph_chosen(self) -> None:
        """Contour order reads the clicked glyph; statistics only shows it."""
        if self.mode == "order":
            self.guard_refresh()
        elif self.glyph_name():
            self.row_selected(self.glyph_name(), self.studio.current)

    def list_names(self) -> None:
        """Fill the glyph list once, with its first glyph highlighted."""
        self.glyph.blockSignals(True)
        try:
            self.glyph.addItems(list(self.names))
            if self.names:
                self.glyph.setCurrentRow(0)
        finally:
            self.glyph.blockSignals(False)
        self.caption.setText(f"Selected glyphs ({len(self.names)})")

    def read(self) -> tuple:
        package = self.studio.package()
        names = readers.all_names(package) if self.whole.isChecked() else self.names
        rows, flagged, columns, sources = [], [], [], []
        if self.mode == "order":
            names = [self.glyph_name()]
        for name in names:
            if not name:
                continue
            glyph = self.studio.native_glyph(name)
            counts = readers.glyph_counts(glyph, self.studio.masters)
            bad = readers.incompatible(counts)
            if bad:
                flagged.append(name)
            sources.append((name, counts))
            for master, layer in readers.master_layers(
                glyph, self.studio.masters
            ).items():
                if self.mode == "order":
                    info = [] if layer.autoLayer else readers.contour_info(layer)
                    columns.append(
                        (master + (" (auto)" if layer.autoLayer else ""), info)
                    )
                    rows.extend(
                        (name, master, (master, index, *start, direction, len(points)))
                        for index, points, start, _, direction in info
                    )
                elif not self.only_flagged.isChecked() or bad:
                    count = counts[master]
                    rows.append(
                        (
                            name,
                            master,
                            (
                                master,
                                *(count if count is not None else ("auto", "auto")),
                                "✗ differ" if bad else "✓",
                            ),
                        )
                    )
        token = (
            tuple(names),
            self.whole.isChecked(),
            self.only_flagged.isChecked(),
            sources,
            columns,
        )
        return rows, flagged, columns, token

    def refresh(self) -> None:
        self.accepted = None
        if not self.names and not self.whole.isChecked():
            self.studio.package()
            self.names = tuple(self.selection())
            self.list_names()
        rows, flagged, columns, token = self.read()
        if token != self.read()[3]:
            raise ValueError("Sources changed during refresh; refresh again.")
        self.table.set_rows(rows)
        self.flagged, self.accepted = flagged, token
        if self.mode == "order":
            self.view.columns = columns
            self.view.update()
        self.say(
            f"{len(rows)} rows; {len(flagged)} glyphs have differing counts. No outlines changed."
        )
        if rows:
            self.row_selected(rows[0][0], rows[0][1])

    def guard_refresh(self) -> None:
        try:
            self.refresh()
        except Exception as error:
            self.accepted = None
            self.say(str(error))

    def ensure_current(self) -> None:
        if self.accepted is None or self.read()[3] != self.accepted:
            raise ValueError(
                "Displayed sources changed; Refresh before using these results."
            )

    def select_flagged(self) -> list[str]:
        self.ensure_current()
        selected = scripting.select_glyphs(
            self.flagged, package_id=int(self.studio.package().id)
        )
        self.say(
            f"Selected {len(selected)} flagged glyphs in the Font window."
        )
        return selected

    def row_selected(self, name: str, layer: str) -> None:
        try:
            self.ensure_current()
            self.studio.preview.load(name, layer)
        except Exception as error:
            self.say(str(error))


def _compatible_check(studio: Doctor) -> Check:
    return native_check(
        "make_compatible",
        "Make Compatible",
        lambda layer, values, context: compatible.changes(
            studio.native_glyph(context.glyph),
            context.master,
            layer,
            list(studio.masters),
        ),
        compatible.CompatibleEditor(),
    )


def show(
    parent: Any = None,
    *,
    package: Any = None,
    selection: Any = None,
    font: Any = None,
    preview: Any = None,
) -> Any:
    """Open three tasks with exact original policies and a read-only TGlyph."""
    provider = package or scripting.current_package
    selected = selection or scripting.names_selected_names
    empty = fontui._no_font_window("Outline Compatibility", provider, parent)
    if empty is not None:
        return empty
    bound = provider()
    identity, masters, master = bound.id, tuple(bound.masters), str(bound.master)

    def captured() -> Any:
        current = provider()
        if current is None or current.id != identity:
            raise ValueError("The font changed; reopen Outline Compatibility.")
        if tuple(current.masters) != masters or str(current.master) != master:
            raise ValueError("The master changed; reopen Outline Compatibility.")
        return current

    shell = fontui.app_shell(
        "Outline Compatibility", "tglyph", parent=parent, package=captured
    )
    try:
        current_font = (font or fontui.current_font)()
        studio = Doctor(shell, font=lambda: current_font, selection=selected)
        studio.APP = "Outline Compatibility"
        studio.reload()
        studio.preview = (preview or _preview)(shell, studio)
        shell.set_preview(studio.preview)
        shell.read_tabs = []
        order = fontui._construct(ReadTab, shell, studio, "order", selected)
        shell.add_tab(TabSpec("Contour Order View", lambda owner: order))
        shell.read_tabs.append(order)
        tab = shell.compatible_tab = OperationTab(studio, _compatible_check(studio))
        tab.bind_actions(tab.widget)
        shell.add_tab(TabSpec("Make Compatible", lambda owner: tab.widget))
        stats = fontui._construct(ReadTab, shell, studio, "statistics", selected)
        shell.add_tab(TabSpec("Node Statistics", lambda owner: stats))
        shell.read_tabs.append(stats)
        studio.reload()
        stats.guard_refresh()
        order.guard_refresh()
        shell.set_about(
            "Outline Compatibility\nCompare contour order and starts; preview cubic promotions before Apply Changes.\n"
            "Node Statistics selects flagged glyphs without editing outlines.\n"
            "FontLab sample inspectors: Apache-2.0. Make Compatible: independent adaptation after Simon Cozens (2017), MIT.\n"
            "https://github.com/simoncozens/GlyphsScripts\nhttps://github.com/fontlabcom/fontlab-python-scriptmix\n"
            "Full credits and terms: Scriptmix NOTICE and LICENSES."
        )
        shell.show()
        fit_columns(order.table.view)  # Size for the panel font applied on show.
    except BaseException as error:
        _cleanup_failure(shell, error)
        raise
    return shell


def _preview(shell: Any, studio: Doctor) -> Any:
    return fontui.glyph_view(
        studio.font(),
        shell.widget,
        layer=studio.current,
        controls=False,
        read_only=True,
        label_prefix=studio.APP,
    )
