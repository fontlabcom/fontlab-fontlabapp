# this_file: src/fontlabapp/studios/shape_generators/angular.py
# SPDX-License-Identifier: Apache-2.0 AND MIT
"""Angularizzle's bound Process/Cancel session inside the generator shell."""

from time import monotonic
from typing import Any

import fontlabapp.fontui as fontui  # noqa: PLR0402 - avoid native parent fallback
from fontlabapp.core import linked_metrics as links
from fontlabapp.qt.help import set_help
from fontlabapp.ui import FlyPage

from .._kerning_ui import get, label, number_field

services = fontui.outline_generators_backends()


def _extent(row: Any) -> tuple[float, float] | None:
    xs = [
        x for path in row.paths for segment in path.segments for x, _ in segment.points
    ]
    return (min(xs), max(xs)) if xs else None


class PreviewBackend:
    """Run the same session planner, recording its result without native writes."""

    def __init__(self, session: Any) -> None:
        self.session = session
        self.after = ()

    def capture(self, deadline: float) -> Any:
        return self.session.source

    def check(self, source: Any, **kwargs: Any) -> None:
        self.session.backend.check(source, **kwargs)

    def apply(self, source: Any, before: Any, after: Any, **kwargs: Any) -> None:
        self.after = after


class AngularPanel(FlyPage):
    """Preserve repeated Process, duplicate batch records and explicit restoration."""

    def __init__(
        self, tool: Any, *, backend: Any = None, preferences: Any = None
    ) -> None:
        super().__init__(tool.shell.widget, say=lambda text: tool.say(text))
        self.tool = tool
        gui = services.qt.QtGui
        try:
            self.session = services.angular_session.Session(
                backend or services.angular_native.NativeBackend()
            )
        except ValueError as error:
            # An unsuitable Angularizzle selection need not block the other generators.
            label(self.widget, self.process, str(error))
            return
        self.accepted = None
        self.settings = None
        if preferences is None:
            self.settings, preferences = services.angular_settings.native_preferences(
                services.qt.QtCore
            )
        self.preferences = preferences
        loaded = services.angular_settings.load(preferences)
        line = gui.QHBoxLayout()
        self.process.addLayout(line)
        self.plane = number_field(
            self.widget,
            line,
            "Step",
            help="Approximate distance between points along "
            "the outline, in font units. Enter a whole number above 4. Larger steps "
            "give fewer, longer straight segments.",
        )
        self.plane.setText(loaded.plane)
        self.detail = gui.QCheckBox("Keep detail", self.widget)
        self.detail.setChecked(loaded.detail)
        line.addWidget(self.detail)
        set_help(
            self.detail,
            "Keep detail",
            "Keeps closely spaced points on the selected outlines. Turning this "
            "off simplifies corners and can make small counters disappear.",
        )
        self.grid = fontui.glyph_table(
            ["Glyph", "Master", "Contours", "After"], self.widget, layer_column=True
        )
        set_help(
            self.grid.view,
            "Contours",
            "Select a row to see the glyph in the first master. Compare its original "
            "contour count with the count after converting curves to straight lines.",
        )
        set_help(
            self.grid.filter_box,
            "Filter",
            "Shows rows matching your text. Process still changes every listed glyph, "
            "including hidden rows.",
        )
        self.process.addWidget(tool.shell.embed(self.grid))
        self.targets = {
            key: (record.glyph_name, str(record.layer.name))
            for key, record in getattr(self.session.backend, "_bound", {}).items()
        }
        self.connect(
            self.grid.row_selected,
            lambda name, layer: self.run(lambda: self.chosen(name, layer)),
        )
        self._show_names()
        self._show_counts()
        if self.targets and tool.preview is not None:
            name, layer = next(iter(self.targets.values()))
            self.chosen(name, layer)
        self.discard_button = gui.QPushButton("Discard preview", self.widget)
        set_help(
            self.discard_button,
            "Discard preview",
            "Clears the proposed counts. Keeps your settings and any changes "
            "already made with Process.",
        )
        self.connect(self.discard_button.clicked, lambda *args: self.run(self.discard))
        self.restore = gui.QPushButton("Restore opening paths", self.widget)
        set_help(
            self.restore,
            "Restore opening paths",
            "Restore requires exactly one selected occurrence. It restores the original "
            "first-master outlines, keeps the colour mark and ends the session. "
            "After processing multiple occurrences, use Edit > Undo.",
        )
        self.connect(self.restore.clicked, lambda *args: self.run(self.cancel))
        self.connect(self.plane.textChanged, lambda *args: self.invalidate())
        self.connect(self.detail.toggled, lambda *args: self.invalidate())
        self.baseline = self.values()
        tool.shell.set_actions(
            self,
            refresh=self.discard,
            preview=self.preview_plan,
            apply=self.apply,
            ready=self.ready,
            dirty=self.dirty,
            apply_label="Process",
            more=(self.restore, self.discard_button),
        )
        if loaded.warning:
            tool.say(loaded.warning)

    def _show_names(self) -> None:
        """The glyphs of this session, in the left area."""
        gui = services.qt.QtGui
        names = list(dict.fromkeys(name for name, _ in self.targets.values()))
        self.inputs.addWidget(gui.QLabel(f"Selected glyphs ({len(names)})", self.widget))
        self.names_list = gui.QListWidget(self.widget)
        set_help(
            self.names_list,
            "Selected glyphs",
            "The glyphs selected when Shape Generators opened. Reopen to change them.",
        )
        for name in names:
            self.names_list.addItem(name)
        self.inputs.addWidget(self.names_list, 1)

    def run(self, action: Any) -> None:
        try:
            action()
        except Exception as error:  # noqa: BLE001 - contain native callback failures
            self.tool.say(str(error))

    def values(self) -> tuple:
        return str(get(self.plane.text)), self.detail.isChecked()

    def invalidate(self) -> None:
        self.accepted = None

    def dirty(self) -> bool:
        return self.accepted is not None or self.values() != self.baseline

    def discard(self) -> None:
        self.accepted = None
        self.baseline = self.values()
        self._show_counts()

    def _show_counts(self, preview: tuple | None = None) -> None:
        rows = self.session.current.values() if preview is None else preview
        after = {row.key: len(row.paths) for row in rows}
        show_after = preview is not None or self.session.processed
        self.grid.set_rows(
            [
                (
                    *self.targets.get(row.key, (row.key, None)),
                    (len(row.paths), after[row.key] if show_after else ""),
                )
                for row in self.session.source.layers
            ]
        )

    def preview_plan(self) -> None:
        self.accepted = None
        self.tool.shell.package()
        if self.session.closed:
            raise ValueError(
                "This Angularizzle session finished. Reopen Shape Generators."
            )
        backend = PreviewBackend(self.session)
        trial = services.angular_session.Session(backend)
        trial.current = dict(self.session.current)
        trial.process(*self.values())
        self._show_counts(backend.after)
        self.accepted = self.values()
        bound = getattr(self.session.backend, "_bound", {})
        note = links.preview(
            bound[row.key].glyph_name
            for row in backend.after
            if row.key in bound
            and links.formulas(bound[row.key].layer)
            and _extent(row) != _extent(self.session.current[row.key])
        )
        links.tooltip(self.tool.shell.status, ())
        self.tool.say(
            "Process will change the listed glyphs in the first master."
            + ("\n" + note if note else "")
        )

    def ready(self) -> bool:
        self.tool.shell.package()
        return (
            not self.session.closed
            and self.accepted is not None
            and self.accepted == self.values()
        )

    def apply(self) -> None:
        if not self.ready():
            raise ValueError("Preview before Process.")
        self.accepted = None
        self.session.process(*self.values())
        self._show_counts()
        prefs = services.angular_settings
        self.preferences[prefs.PLANE], self.preferences[prefs.CHECK] = self.values()
        if self.settings is not None:
            prefs.persist(
                services.qt.QtCore,
                self.settings,
                self.preferences,
                (prefs.PLANE, prefs.CHECK),
            )
        if self.tool.preview is not None:
            self.tool.preview.refresh()
        self.restore.setEnabled(not self.session.closed)
        text = (
            "Processed the first master. Use Edit > Undo to reverse the batch."
            if self.session.batch
            else "Processed the first master. Restore keeps the colour mark."
        )
        linked = getattr(self.session.backend, "linked", {})
        links.tooltip(self.tool.shell.status, linked)
        self.tool.say(text + ("\n" + links.result(linked) if linked else ""))

    def cancel(self) -> None:
        self.tool.shell.package()
        self.session.cancel()
        self._show_counts()
        self.accepted = None
        if self.tool.preview is not None:
            self.tool.preview.refresh()
        self.restore.setEnabled(False)
        self.tool.say(
            "Restored the original paths and kept the colour mark."
            if self.session.processed
            else "Reopen Shape Generators to process glyphs."
        )

    def chosen(self, name: str, layer: Any) -> None:
        self.tool.shell.package()
        self.session.backend.check(
            self.session.source,
            selection=False,
            deadline=monotonic() + services.angular_session.ACTION_SECONDS,
        )
        if self.tool.preview is not None:
            self.tool.preview.load(name, layer)

    def close(self) -> None:
        if hasattr(self, "session"):
            self.session.close()
        super().close()
