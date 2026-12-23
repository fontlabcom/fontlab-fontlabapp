# this_file: src/fontlabapp/studios/vertical_metrics/angle.py
# SPDX-License-Identifier: Apache-2.0
"""Italic angle tab: Italic Angle (Masters).

Refresh captures every master's italic angle (``masters.angles.model.capture``,
an immutable ``AngleSnapshot``). One row per master with an angle box
(−45° to 45°, one decimal; "(current)" marks the current master) and the
original gauge of slanted stems. The status line counts the masters whose
box differs from the snapshot. "Apply Changes" writes exactly those through
the original writer ``masters.angles.model.apply`` (it refuses a font that is
no longer current or whose angles or masters changed since Refresh, and the
blueScale check, fl#8531) as one ``Vertical Metrics: set italic angle of
<masters>`` Undo step. Native qualification of the writer stays with T29
(Scriptmix TODO:31, App TODO:65).
"""

from typing import Any

from PythonQt import QtCore, QtGui

from fontlabapp.core.scripting import vertical_metrics_views

from fontlabapp.qt.help import escape_help, set_help

from .._kerning import ERRORS, Tool
from .._kerning_ui import get, spin
from . import _shared


class AnglePanel(_shared.EditPanel):
    """Italic Angle."""

    def __init__(self, tool: Tool) -> None:
        super().__init__(tool)
        self.view = QtGui.QTableWidget(0, 2, self.widget)
        self.view.setHorizontalHeaderLabels(["Master", "Italic angle"])
        self.view.setAccessibleName("Italic angles")
        self.layout.addWidget(self.view, 1)
        self.gauge: Any = None
        set_help(
            self.view,
            "Italic angles",
            "Edit the slant in degrees for each master. Apply sets all edited angles "
            "in one Undo step without slanting the outlines.",
        )
        self.actions(
            "Restores the italic angles of all masters from the font.", self.recheck
        )

        self.snapshot: Any = None
        self.spins: dict[str, Any] = {}
        self.displayed: dict[str, float] = {}
        #: Why Apply waits: another font or master is current. Empty when it need not.
        #: ``idle`` is the same hint for a tab without typed angles.
        self.away = self.idle = ""

    def make_gauge(self) -> None:
        if self.gauge is None:
            self.gauge = vertical_metrics_views().Gauge(self.widget)
            # The gauge needs room for every master, even in a narrow window.
            scroll = QtGui.QScrollArea(self.widget)
            scroll.setFrameShape(QtGui.QFrame.NoFrame)
            scroll.setWidgetResizable(True)
            scroll.setWidget(self.gauge)
            self.layout.insertWidget(1, scroll, 1)
            set_help(
                self.gauge,
                "Slant preview",
                "Compares the edited angles with upright stems across all masters.",
            )

    def clear(self) -> None:
        self.snapshot, self.spins, self.displayed = None, {}, {}
        self.away = self.idle = ""
        self.view.setRowCount(0)
        if self.gauge is not None:
            self.gauge.before_draw = None
            self.gauge.masters = []
            self.gauge.set_angles([])
        self.can_apply = False
        self.status.setText("")

    def refresh(self) -> None:
        self.clear()
        tool = self.tool
        if tool.package is None:
            self.subtitle.setText("Open a font first.")
            self.status.setText("")
            return
        self.make_gauge()
        found = _shared.backends().angles
        snapshot = found.capture(tool.shell.package())
        self.view.setRowCount(len(snapshot.angles))
        for number, (master, angle) in enumerate(snapshot.angles):
            current = "  (current)" if master == snapshot.current_master else ""
            item = QtGui.QTableWidgetItem(master + current)
            item.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsSelectable)
            self.view.setItem(number, 0, item)
            box = spin(self.widget, found.MIN_ANGLE, found.MAX_ANGLE, angle, suffix="°", decimals=1,
                       slot=self.recheck)  # fmt: skip
            box.setAccessibleName(f"Italic angle of {master}")
            set_help(
                box,
                f"Italic angle of {escape_help(master)}",
                "Enter degrees from −45 to 45. A negative angle leans right.",
                label=item,
            )
            self.view.setCellWidget(number, 1, box)
            self.spins[master] = box
            self.displayed[master] = get(box.value)
        self.view.resizeRowsToContents()
        self.snapshot = snapshot
        self.gauge.before_draw = self.check_source
        self.gauge.report = self.status.setText
        self.gauge.masters = [master for master, _ in snapshot.angles]
        self.subtitle.setText(
            f"{_shared.plural(len(snapshot.angles), 'master')} · negative angles lean right"
        )
        self.show_plan()

    def check_source(self) -> None:
        """The native gauge calls this immediately before each paint.

        Reading another master's angle switches the master, so a paint compares
        only the current one; Apply compares them all. Another current font or
        master keeps the typed angles, and Apply refuses until the user is back.
        """
        try:
            package = self.tool.shell.package()
        except ERRORS as error:  # another font is current: keep the typed angles
            self.hold(str(error), str(error))
            return
        try:
            snapshot = self.snapshot
            angles = dict(snapshot.angles)
            if (
                package.id != snapshot.package_id
                or list(package.masters) != list(angles)
                or float(package.italicAngle_value) != angles[package.master]
            ):
                raise ValueError("Source angles or masters changed. Refresh this tab.")
        except Exception as error:
            self.failed(error)
            self.update_footer()
            raise
        if package.master != snapshot.current_master:
            self.hold(
                f"Make {snapshot.current_master} the current master again to apply, "
                "or press Revert to start over.",
                "The current master changed. Press Refresh to show it.",
            )
        elif self.away:
            self.hold("", "")

    def hold(self, reason: str, idle: str) -> None:
        """Keep the typed angles, but let Apply refuse while there is a ``reason``."""
        if reason != self.away:
            old, self.away, self.idle = self.away, reason, idle
            self.show_plan()
            if old and get(self.tool.shell.status.text).endswith(old):
                self.tool.say("Ready.")
            self.update_footer()

    def recheck(self, *args: Any) -> bool:
        """Compare with the font now; False when it changed and the tab was cleared.

        FontLab does not repaint the preview after a master switch, so every
        action of the tab asks for itself.
        """
        if self.snapshot is None:
            return True
        try:
            self.check_source()
        except ERRORS:  # ``failed`` has shown the reason
            return False
        self.show_plan()
        self.update_footer()
        return True

    def run(self, action: Any) -> Any:
        if not self.recheck() and action == self.apply_checked:
            return None
        return super().run(action)

    def revert(self) -> None:
        self.refresh()
        self.tool.say("Ready.")

    def dirty(self) -> bool:
        """Typed angles are a draft also under another font or master (Refresh asks this)."""
        self.recheck()
        return bool(self.pending())

    def stale(self) -> bool:
        """True when the font no longer has the angles this tab was filled from."""
        try:
            package = self.tool.shell.package()
        except ERRORS:
            return False
        try:
            found = _shared.backends().angles.capture(package)
        except ERRORS:
            return True
        old = self.snapshot
        return (found.package_id, found.angles) != (old.package_id, old.angles)

    def edited(self) -> dict[str, float]:
        if self.snapshot is None:
            return {}
        # The spin box rounds to tenths. Keep the raw angle until its display changes.
        values = dict(self.snapshot.angles)
        for master, box in self.spins.items():
            value = float(get(box.value))
            if value != self.displayed[master]:
                values[master] = value
        return values

    def pending(self) -> list[str]:
        if self.snapshot is None:
            return []
        edited = self.edited()
        return [master for master, old in self.snapshot.angles if edited[master] != old]

    def show_plan(self) -> None:
        edited = self.edited()
        if self.gauge is not None and self.snapshot is not None:
            self.gauge.set_angles(
                [(master, edited[master]) for master, _ in self.snapshot.angles]
            )
        pending = self.pending()
        self.can_apply = bool(pending)
        changed = f"{_shared.plural(len(pending), 'master')} changed"
        self.status.setText(
            (self.away or changed)
            if pending
            else (self.idle or "Edit an angle to change it")
        )

    def apply(self) -> None:
        pending = self.pending()
        if self.snapshot is None or not pending:
            raise ValueError("Nothing to change.")
        if self.away:
            raise ValueError(self.away)
        title = _shared.label("set italic angle", pending)
        try:
            changed = _shared.backends().angles.apply(
                self.snapshot, self.edited(), undo_name=title
            )
        except ERRORS:
            if self.stale():
                self.clear()
            raise
        self.tool.reload()
        self.tool.say(
            f"Set the italic angle of {_shared.plural(len(changed), 'master')}"
        )


__all__ = ["AnglePanel"]
