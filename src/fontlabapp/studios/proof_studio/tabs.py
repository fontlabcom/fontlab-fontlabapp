# this_file: src/fontlabapp/studios/proof_studio/tabs.py
# SPDX-License-Identifier: Apache-2.0
"""Proof Studio tab panel: generator, choice, part and seed pickers, fields, preview, copy and open.

What: one ``GeneratorTab`` per registry tab (Patterns, Text, Word finder, Waterfall, By master). Each generator gets a
page of its own fields and action buttons; changing the generator, choice,
part, seed or a field regenerates the proof and previews it in TMetrics
(contract §1.8). The read-only text box shows the exact text that Copy puts
on the clipboard; a report box shows action reports (coverage by glyph).
"Open in Glyph tab" runs the absorbed script's backend. A generator
with a settings namespace loads from it at build and saves after user
edits (or on its explicit Save action). Nothing here writes to the font.
Used by ``fontlabapp.studios.proof_studio`` (tab builders).
"""

from collections.abc import Callable
from typing import Any

from PythonQt import QtCore, QtGui

from fontlabapp.core.scripting import proof_view_types, proof_studio_backends
from fontlabapp.qt.help import escape_help, set_help
from fontlabapp.ui import FlyPage

from .._kerning_ui import debounce_text, helped, row as _row
from .generators import Context, Field, Generator, Outcome, Proof, for_tab
from .session import Studio, clear_canvas

OPEN = "Open in Glyph tab"
TYPED = ("text", "line")
#: Kinds that wait for a pause when the generator reads the whole font.
DELAYED = (*TYPED, "int")
SEED_ERROR = "Enter a whole number or leave Seed empty for a new sample."


def _combo(owner: Any, layout: Any, label: str) -> tuple[Any, Any]:
    """A caption and its combo on one line of ``layout``."""
    line = QtGui.QHBoxLayout()
    layout.addLayout(line)
    caption = QtGui.QLabel(label, owner)
    line.addWidget(caption)
    combo = QtGui.QComboBox(owner)
    caption.setBuddy(combo)
    combo.setAccessibleName(label)
    line.addWidget(combo, 1)
    return caption, combo


class _Page(FlyPage):
    """The page of one proof tab; closing it closes the tab's timer and views."""

    tab: Any = None

    def close(self) -> None:
        if self.tab is not None:
            self.tab.close()
        super().close()


def _get(owner: Any, name: str) -> Any:
    """A Qt property that PythonQt exposes as a value and PySide6 as a method."""
    item = getattr(owner, name)
    return item() if callable(item) else item


def _index(combo: Any) -> int:
    """``currentIndex`` is a property in PythonQt and a method in PySide6."""
    return int(_get(combo, "currentIndex"))


def _clipboard(text: str) -> None:
    QtGui.QApplication.clipboard().setText(text)


def _settings(organization: str, application: str) -> Any:
    """The absorbed tool's own QSettings namespace, fallbacks off (as the originals)."""
    settings = QtCore.QSettings(organization, application)
    settings.setFallbacksEnabled(False)
    return settings


class GeneratorTab:
    """Controls for the generators of one registry tab over the shared studio."""

    def __init__(
        self,
        studio: Studio,
        title: str,
        *,
        clipboard: Callable[[str], Any] = _clipboard,
        settings: Callable[[str, str], Any] | None = None,
        generators: tuple[Generator, ...] | None = None,
        parent: Any = None,
        page: Any = None,
    ) -> None:
        self.studio = studio
        self.title = title
        self.clipboard = clipboard
        self.settings_factory = (
            settings or getattr(studio, "settings", None) or _settings
        )
        self.generators = for_tab(title) if generators is None else generators
        self.proof: Proof | None = None
        self.settings: dict[str, Any] = {}
        self.inputs: dict[str, dict[str, Any]] = {}
        self.extras: dict[str, dict[str, Any]] = {}
        self.notes: dict[str, Any] = {}
        self.canvases: dict[str, Any] = {}
        self.patterns: dict[str, tuple[int, Proof, str]] = {}
        self.closed = self.busy = self.typed = False
        self.filter_proof = Proof(("",))
        self.copy_json = None
        self.page = _Page(parent) if page is None else page
        self.page.tab = self
        self.widget = self.page.widget
        self.on_actions: Callable[[], Any] | None = None
        self.buttons: list[Any] = []
        self.generator_buttons: dict[str, list[Any]] = {}
        # What the proof is made from goes left; a tab without such a choice has
        # one area only.
        split = len(self.generators) > 1 or any(
            len(g.choices) > 1 or any(f.kind == "master" for f in g.fields)
            for g in self.generators
        )
        side = self.page.inputs if split else self.page.process
        layout = self.page.process
        caption, self.picker = _combo(self.widget, side, "Proof")
        set_help(
            self.picker,
            "Proof",
            "Choose the kind of proof to see its settings and text.",
            label=caption,
        )
        if len(self.generators) < 2:
            caption.hide()
            self.picker.hide()
        self.choice_caption, self.choice = _combo(self.widget, side, "Source")
        self.part_caption, self.part = _combo(self.widget, side, "Tab")
        self.master_pages = QtGui.QStackedWidget(self.widget)
        side.addWidget(self.master_pages)
        if split:
            side.addStretch(1)
        row = QtGui.QHBoxLayout()
        layout.addLayout(row)
        self.seed_caption = QtGui.QLabel("Seed", self.widget)
        row.addWidget(self.seed_caption)
        self.seed = QtGui.QLineEdit(self.widget)
        self.seed.setAccessibleName("Seed")
        self.seed.setPlaceholderText("random")
        self.seed.setMaximumWidth(76)
        self.seed_caption.setBuddy(self.seed)
        set_help(
            self.seed,
            "Seed",
            "Enter a whole number to repeat a random sample. Leave blank for a new sample each time you refresh.",
            label=self.seed_caption,
        )
        row.addWidget(self.seed)
        row.addStretch(1)
        for generator in self.generators:
            self.picker.addItem(generator.title)
        self.pages = QtGui.QStackedWidget(self.widget)
        layout.addWidget(self.pages)
        masters = self._masters()
        for generator in self.generators:
            self.pages.addWidget(self._page(generator, masters))
        caption = QtGui.QLabel("Proof text", self.widget)
        layout.addWidget(caption)
        self.copy_button = self._action(
            "Copy",
            self.copy,
            "Copies the entire displayed part of the proof, including line breaks and glyph names.",
        )
        self.open_preview = self._action(
            "Open preview",
            lambda: self.open(preview=True),
            "Opens the displayed sample exactly as shown, including seeded samples.",
        )
        self.open_button = self._action(OPEN, self.open, "")
        self.text = QtGui.QPlainTextEdit(self.widget)
        self.text_max_height = _get(self.text, "maximumHeight")
        caption.setBuddy(self.text)
        self.text.setReadOnly(True)
        self.text.setAccessibleName("Proof text")
        set_help(
            self.text,
            "Proof text",
            "Shows the text that Copy puts on the clipboard, including line breaks. Select a passage here to copy just that part with the keyboard.",
            label=caption,
        )
        layout.addWidget(self.text, 1)
        self.report = QtGui.QPlainTextEdit(self.widget)
        self.report.setReadOnly(True)
        self.report.setAccessibleName("Coverage")
        set_help(
            self.report,
            "Coverage",
            "Lists glyph names and Unicode values for the last sample checked. Missing characters have no glyph in this font.",
        )
        self.report.hide()
        layout.addWidget(self.report)
        # These generators read the whole font; the others keep up with every key.
        self.timer = debounce_text(
            self,
            [
                self.inputs[generator.key][spec.key]
                for generator in self.generators
                if generator.uses_font
                for spec in generator.fields
                if spec.kind in TYPED
            ],
            self._typing,
            self.regenerate,
        )
        for generator in self.generators:
            for spec in generator.fields:
                if generator.uses_font and spec.kind == "int":
                    control = self.inputs[generator.key][spec.key]
                    self.connect(control.valueChanged, self._number_typed)
                    self.connect(control.editingFinished, self.settle)
        self._fill_choices()
        self.picker.currentIndexChanged.connect(lambda *args: self._fill_choices())
        self.choice.currentIndexChanged.connect(lambda *args: self.regenerate())
        self.part.currentIndexChanged.connect(lambda *args: self.show_part())
        self.seed.textChanged.connect(lambda *args: self.regenerate())

    # Build ---------------------------------------------------------------------
    def _action(self, text: str, slot: Callable[[], Any], help: str) -> Any:
        """A button for the action bar; the window shows the current proof's ones."""
        button = QtGui.QPushButton(text, self.widget)
        button.setAccessibleName(text)
        button.clicked.connect(lambda *args: slot())
        self.buttons.append(helped(button, text, help))
        return button

    def bar_buttons(self) -> list[Any]:
        """The buttons of the current proof, the main one last."""
        generator = self.generator()
        if generator is None:
            return []
        shown = list(self.generator_buttons.get(generator.key, ()))
        if generator.seeded:
            shown.append(self.open_preview)
        if generator.opens:
            return [self.copy_button, *shown, self.open_button]
        return [*shown, self.copy_button]

    def primary(self) -> Any:
        buttons = self.bar_buttons()
        return buttons[-1] if buttons else "refresh"

    def _masters(self) -> tuple[tuple[str, ...], str]:
        """Master names and the active master, read once when a generator has a Master field."""
        if not any(f.kind == "master" for g in self.generators for f in g.fields):
            return (), ""
        try:
            self.studio.checked_package()
            facts = self.studio.facts()
        except Exception as error:  # noqa: BLE001 - an empty Master list, the reason in the status
            self.studio.shell.set_status(f"Masters were not read: {error}")
            facts = None
        return (facts.masters, facts.master) if facts is not None else ((), "")

    def _page(self, generator: Generator, masters: tuple[tuple[str, ...], str]) -> Any:
        page = QtGui.QWidget()
        layout = QtGui.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        note = QtGui.QLabel("", page)
        note.setTextFormat(QtCore.Qt.PlainText)
        note.setWordWrap(True)
        note.hide()
        layout.addWidget(note)
        self.notes[generator.key] = note
        field_row = None
        inputs = self.inputs[generator.key] = {}
        self.extras[generator.key] = {}
        master_page = QtGui.QWidget()
        master_layout = QtGui.QVBoxLayout(master_page)
        master_layout.setContentsMargins(0, 0, 0, 0)
        self.master_pages.addWidget(master_page)
        own = self.generator_buttons[generator.key] = []
        for spec in generator.fields:
            if spec.kind == "master":
                control = self._control(spec, master_page, masters)
                _row(master_page, master_layout, spec.label, control, help=spec.help)
                inputs[spec.key] = control
                continue
            control = self._control(spec, page, masters)
            if spec.key not in ("max_len", "size", "master") or field_row is None:
                field_row = QtGui.QHBoxLayout()
                layout.addLayout(field_row)
            _row(page, field_row, spec.label, control, help=spec.help)
            inputs[spec.key] = control
        if generator.canvas:
            self.canvases[generator.key] = self._canvas(generator, page, layout)
        if generator.actions:
            row = QtGui.QHBoxLayout()
            layout.addLayout(row)
            if generator.key == "text-filter":
                self.new_tab = QtGui.QCheckBox("Open in a new tab", page)
                set_help(
                    self.new_tab,
                    "Open in a new tab",
                    "Opens the filtered text in the original font when you click Simplify.",
                )
                row.addWidget(self.new_tab)
                self.simplify_button = self._action(
                    "Simplify",
                    self.simplify,
                    "Applies the character set and saves the result. A bad expression leaves the previous result intact.",
                )
                own.append(self.simplify_button)
            for action in generator.actions:
                button = self._action(
                    action.label,
                    lambda a=action, g=generator: self.run(g, a),
                    action.help,
                )
                own.append(button)
                if generator.key == "master-text" and action.label == "Open preset":
                    self.open_preset = button
            if generator.key == "saved-sample":
                self.copy_json = self._action(
                    "Copy JSON",
                    lambda: self.clipboard(self.coverage_json),
                    "Copies the checked sample, glyph count and covered and missing Unicode values as JSON.",
                )
                own.append(self.copy_json)
                inputs["sample"].textChanged.connect(lambda *args: self._report(""))
        if generator.settings is not None:
            self.settings[generator.key] = self.settings_factory(*generator.settings)
            outcome = self.studio.load(generator, self.settings[generator.key])
            if outcome is not None:
                self._apply(generator, outcome)
                if outcome.status:
                    note.setText(outcome.status)
                    note.show()
            if generator.key == "master-text":
                if (
                    outcome is None
                    or self.values(generator)["custom"] != outcome.values["custom"]
                ):
                    self.extras[generator.key]["custom_held"] = True
                inputs["custom"].textChanged.connect(self._custom_changed)
        for spec in generator.fields:
            if not (generator.uses_font and spec.kind in DELAYED):
                self._connect(spec, inputs[spec.key])
        return page

    def _custom_changed(self, *args: Any) -> None:
        self.extras["master-text"]["custom_held"] = False

    def _canvas(self, generator: Generator, page: Any, layout: Any) -> Any:
        """The absorbed panel's own stacked proof view, scrollable; None when it cannot be built."""
        try:
            view = getattr(proof_view_types(), generator.canvas)()
        except Exception as error:  # noqa: BLE001 - keep the tab; the reason goes to the status
            message = f"{generator.title}: stacked view unavailable: {error}"
            self.notes[generator.key].setText(message)
            self.notes[generator.key].show()
            self.studio.shell.set_status(message)
            return None

        def drawing_failed(error: str) -> None:
            clear_canvas(view)
            self.status = f"{generator.title}: Drawing failed: {error}"
            self.studio.shell.set_status(self.status)

        view.before_draw = self.studio.checked_package
        view.on_error = drawing_failed
        view.setAccessibleName(f"{generator.title} proof")
        scroll = QtGui.QScrollArea(page)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtGui.QFrame.NoFrame)
        set_help(
            view,
            f"{generator.title} proof",
            "Compares the same text without kerning. A red box marks a missing glyph.",
        )
        scroll.setWidget(view)
        layout.addWidget(scroll, 1)
        return view

    def _control(
        self, spec: Field, page: Any, masters: tuple[tuple[str, ...], str]
    ) -> Any:
        if spec.kind == "text":
            control = QtGui.QPlainTextEdit(page)
            control.setPlainText(str(spec.default))
            control.setMaximumHeight(70)
        elif spec.kind == "int":
            control = QtGui.QSpinBox(page)
            control.setRange(spec.minimum, spec.maximum)
            control.setMaximumWidth(76)
            control.setValue(int(spec.default))
        elif spec.kind in ("combo", "master"):
            control = QtGui.QComboBox(page)
            names, active = masters
            items = names if spec.kind == "master" else spec.items
            for item in items:
                control.addItem(item)
            if spec.kind == "master":
                control.setCurrentIndex(names.index(active) if active in names else 0)
            else:
                control.setCurrentIndex(int(spec.default))
        else:
            control = QtGui.QLineEdit(page)
            control.setText(str(spec.default))
            if spec.placeholder:
                control.setPlaceholderText(spec.placeholder)
        control.setAccessibleName(spec.label)
        return control

    def _connect(self, spec: Field, control: Any) -> None:
        signal = {
            "text": "textChanged",
            "int": "valueChanged",
            "combo": "currentIndexChanged",
            "master": "currentIndexChanged",
        }.get(spec.kind, "textChanged")
        getattr(control, signal).connect(lambda *args: self.regenerate())

    def connect(self, signal: Any, slot: Callable[..., Any]) -> None:
        """Owner hook of ``debounce_text``: ignore signals after the window closed."""
        signal.connect(lambda *args: None if self.closed else slot())

    def _typing(self) -> None:
        self.typed = True

    def _number_typed(self) -> None:
        self._typing()
        self.timer.start(250)

    def settle(self) -> None:
        """Bring the proof up to date with what was typed in the last moment."""
        if self.typed:
            self.regenerate()

    # State ---------------------------------------------------------------------
    def generator(self) -> Generator | None:
        index = _index(self.picker)
        return self.generators[index] if 0 <= index < len(self.generators) else None

    def choice_key(self) -> str | None:
        generator, index = self.generator(), _index(self.choice)
        if generator is None or not 0 <= index < len(generator.choices):
            return None
        return generator.choices[index][1]

    def values(self, generator: Generator | None = None) -> dict[str, Any]:
        """The generator's field values (by key) plus values its load/actions keep."""
        generator = generator or self.generator()
        if generator is None:
            return {}
        values = dict(self.extras[generator.key])
        for spec in generator.fields:
            control = self.inputs[generator.key][spec.key]
            if spec.key == "custom":
                try:
                    values[spec.key] = (
                        proof_studio_backends().master_text.ui.custom_text(
                            control, lambda: None
                        )
                    )
                except (ValueError, RuntimeError) as error:
                    values.update(custom="", custom_held=True, custom_error=str(error))
            elif spec.kind == "text":
                values[spec.key] = control.toPlainText()
            elif spec.kind == "int":
                values[spec.key] = int(_get(control, "value"))
            elif spec.kind == "combo":
                values[spec.key] = _index(control)
            elif spec.kind == "master":
                values[spec.key] = str(_get(control, "currentText"))
            else:
                values[spec.key] = str(_get(control, "text"))
        return values

    def seed_value(self) -> int | None:
        """The Seed field as an int; None when empty. ValueError when not a whole number."""
        text = str(_get(self.seed, "text")).strip()
        if not text:
            return None
        try:
            return int(text)
        except ValueError:
            raise ValueError(SEED_ERROR) from None

    def context(self) -> Context | None:
        generator, key = self.generator(), self.choice_key()
        if generator is None or key is None:
            return None
        settings = self.settings.get(generator.key)
        values = self.values(generator)
        if generator.key == "master-text":
            values["opening"] = self.studio.master_opening
        return Context(
            key,
            values,
            settings,
            self.proof,
            max(_index(self.part), 0),
            cancelled=lambda: self.closed,
            show_report=self._report,
        )

    def _report(self, text: str, *, coverage_json: str = "") -> None:
        if self.copy_json is not None:
            self.coverage_json = coverage_json
            self.copy_json.setEnabled(bool(coverage_json))
        self.report.setPlainText(text)
        self.report.setVisible(bool(text))

    def _apply(self, generator: Generator, outcome: Outcome) -> None:
        """Set the outcome's combo items and values without triggering edits."""
        inputs = self.inputs[generator.key]
        kinds = {spec.key: spec.kind for spec in generator.fields}
        for key, items in outcome.items.items():
            control = inputs[key]
            control.blockSignals(True)
            control.clear()
            for index, item in enumerate(items):
                if key == "preset" and len(item) > 30:
                    control.addItem(f"{index}. {item[:24]}…")
                    control.setItemData(index, escape_help(item), QtCore.Qt.ToolTipRole)
                else:
                    control.addItem(item)
            control.blockSignals(False)
        for key, value in outcome.values.items():
            if key == "output" and generator.key == "text-filter":
                self.filter_proof = Proof((value,))
                continue
            if key not in inputs:
                self.extras[generator.key][key] = value
                continue
            control, kind = inputs[key], kinds[key]
            control.blockSignals(True)
            if kind == "text":
                control.setPlainText(str(value))
            elif kind == "int":
                control.setValue(int(value))
            elif kind == "combo":
                control.setCurrentIndex(int(value))
            elif kind == "master":
                index = control.findText(str(value))
                control.setCurrentIndex(max(index, 0))
            else:
                control.setText(str(value))
            control.blockSignals(False)
        if outcome.report is not None:
            self._report(
                outcome.display or outcome.report,
                coverage_json=outcome.report if generator.key == "saved-sample" else "",
            )

    # Actions -------------------------------------------------------------------
    def _fill_choices(self) -> None:
        self.timer.stop()
        self.typed = False
        generator = self.generator()
        self.choice.blockSignals(True)
        self.choice.clear()
        for label, _key in generator.choices if generator else ():
            self.choice.addItem(label)
        saved = self.patterns.get(generator.key) if generator else None
        if saved:
            self.choice.setCurrentIndex(saved[0])
        self.choice.blockSignals(False)
        many = generator is not None and len(generator.choices) > 1
        self.choice.setVisible(many)
        self.choice_caption.setVisible(many)
        choice = generator.choice_label if generator else "Source"
        part = generator.part_label if generator else "Tab"
        self.choice_caption.setText(choice)
        self.choice.setAccessibleName(choice)
        self.part_caption.setText(part)
        self.part.setAccessibleName(part)
        set_help(
            self.choice,
            choice,
            generator.choice_help
            if generator and generator.choice_help
            else "Chooses the source of the proof text.",
            label=self.choice_caption,
        )
        set_help(
            self.part,
            part,
            {
                "Size": "Shows this size in the top preview, in pixels. The waterfall below keeps all sizes.",
                "Master": "Shows this master in the top preview. The comparison still includes all masters.",
            }.get(
                part, "Shows one part of a multi-part proof. Copy takes only this part."
            ),
            label=self.part_caption,
        )
        opening = "Opens the displayed text in a new Glyph tab in the current font."
        if generator and generator.seeded:
            opening = "Draws a fresh sample and opens it in the original font. Use Open preview for the displayed sample."
        elif generator and generator.open_help:
            opening = generator.open_help
        elif generator and not generator.opens:
            opening = "Use Copy to take this proof to a Glyph tab."
        set_help(self.open_button, OPEN, opening)
        seeded = generator is not None and generator.seeded
        self.open_preview.setVisible(seeded)
        self.seed.setVisible(seeded)
        self.seed_caption.setVisible(seeded)
        self.open_button.setEnabled(generator is not None and generator.opens)
        self.open_button.setVisible(generator is not None and generator.opens)
        if generator is not None:
            stacked = self.canvases.get(generator.key) is not None
            policy = QtGui.QSizePolicy
            self.pages.setSizePolicy(
                policy.Preferred, policy.Expanding if stacked else policy.Maximum
            )
            height = self.text_max_height
            if stacked:
                height = 3 * QtGui.QFontMetrics(_get(self.text, "font")).height() + 10
            self.text.setMaximumHeight(height)
            self.pages.setCurrentIndex(self.generators.index(generator))
            self.pages.setVisible(
                bool(generator.fields or generator.actions or generator.canvas)
            )
            index = self.generators.index(generator)
            self.master_pages.setCurrentIndex(index)
            self.master_pages.setVisible(
                any(f.kind == "master" for f in generator.fields)
            )
        if self.on_actions is not None:
            self.on_actions()
        self._report("")
        if generator and generator.key == "text-filter":
            self._restore_filter()
        elif saved:
            _, self.proof, self.status = saved
            self.studio.shell.set_status(self.status)
            self._display_parts()
        else:
            self.regenerate()

    def refresh(self) -> Proof | None:
        """The Refresh button: read the font again, also for Master text comparison."""
        generator = self.generator()
        if generator and generator.key == "master-text":
            self.studio.master_opening = None
        return self.regenerate()

    def regenerate(self) -> Proof | None:
        """Make the proof for the current generator, choice, seed and fields, then preview part 1."""
        self.timer.stop()
        self.typed = False
        generator, key = self.generator(), self.choice_key()
        self.proof = None
        if generator and key:
            try:
                seed = self.seed_value() if generator.seeded else None
            except ValueError as error:
                self.studio.shell.set_status(str(error))
            else:
                self.proof = self.studio.generate(
                    generator, key, seed=seed, values=self.values(generator)
                )
        if generator and generator.save is not None:
            self.studio.save(
                generator,
                self.settings[generator.key],
                self.values(generator),
                self.proof or self.filter_proof,
            )
        if generator and generator.key == "text-filter":
            self.open_button.setEnabled(bool(self.proof and self.proof.parts[0]))
            if self.proof is None:
                self.status = _get(self.studio.shell.status, "text")
                return None
            self.filter_proof = self.proof
        if generator and generator.key == "master-text":
            self._report(self.proof.report if self.proof else "")
            self.open_button.setEnabled(bool(self.proof and self.proof.parts))
            self.open_preset.setEnabled(
                _index(self.inputs[generator.key]["preset"]) > 0
            )
        self._display_parts()
        if generator and key and generator.key in self.canvases:
            self.studio.paint(generator, key, self.canvases[generator.key], self.proof)
        self.status = _get(self.studio.shell.status, "text")
        if generator and generator.uses_selection:
            if self.proof:
                self.patterns[generator.key] = (
                    _index(self.choice),
                    self.proof,
                    self.status,
                )
            else:
                self.patterns.pop(generator.key, None)
        return self.proof

    def _display_parts(self) -> None:
        parts = len(self.proof.parts) if self.proof else 0
        labels = self.proof.labels if self.proof and self.proof.labels else ()
        self.part.blockSignals(True)
        self.part.clear()
        for number in range(parts):
            self.part.addItem(
                labels[number]
                if number < len(labels)
                else f"Tab {number + 1} of {parts}"
            )
        self.part.setEnabled(parts > 1)
        self.part.setVisible(parts > 1)
        self.part_caption.setVisible(parts > 1)
        self.part.blockSignals(False)
        self.show_part()

    def close(self) -> None:
        """The window is closing: cancel a running Master text comparison Open."""
        self.closed = True
        self.timer.stop()
        for view in self.canvases.values():
            if view is not None:
                view.before_draw = view.on_error = None
                clear_canvas(view)

    def _restore_filter(self) -> None:
        generator = self.generator()
        valid = self.studio.generate(
            generator, "text-filter", values={"characters": self.values()["characters"]}
        )
        self.proof = self.filter_proof if valid else None
        self.open_button.setEnabled(bool(self.proof and self.proof.parts[0]))
        if valid:
            self.studio.shell.set_status("Click Simplify to apply the character set.")
        self._display_parts()
        self.status = _get(self.studio.shell.status, "text")

    def simplify(self) -> None:
        if self.regenerate() is not None and self.new_tab.isChecked():
            self.open()

    def show_part(self) -> str:
        """Preview the chosen part and show its exact text."""
        self.settle()
        generator = self.generator()
        if self.proof and generator and (generator.uses_selection or generator.canvas):
            try:
                self.studio.checked_package()
            except (ValueError, RuntimeError) as error:
                self.proof = None
                self.patterns.clear()
                clear_canvas(self.canvases.get(generator.key))
                self.status = str(error)
                self.studio.shell.set_status(self.status)
        proof = self.proof
        if generator and generator.key == "text-filter" and proof is None:
            proof = self.filter_proof
        part = max(_index(self.part), 0)
        self.text.setPlainText(
            proof.parts[part] if proof and part < len(proof.parts) else ""
        )
        try:
            return self.studio.show(proof, part)
        except Exception as error:  # noqa: BLE001 - contain TMetrics errors in Qt slots
            if generator and generator.canvas:
                self.proof = None
                clear_canvas(self.canvases.get(generator.key))
            self.status = f"Preview unavailable: {error}"
            self.studio.shell.set_status(self.status)
            return ""

    def copy(self) -> str | None:
        generator = self.generator()
        if generator and generator.key == "word-finder":
            previous = self.proof
            fresh = self.regenerate()
            if fresh is None or not fresh.parts[0]:
                return None
            if fresh != previous:
                self.studio.shell.set_status(
                    "Words changed. Review the result and copy again."
                )
                return None
            text = fresh.parts[0]
            self.clipboard(text)
            self.studio.shell.set_status(f"Copied {len(text.split())} words")
            return text
        self.settle()
        return self.studio.copy(self.proof, max(_index(self.part), 0), self.clipboard)

    def open(self, *, preview: bool = False) -> bool:
        if self.closed or self.busy:
            return False
        self.settle()
        generator, context = self.generator(), self.context()
        if generator is None or context is None:
            return False
        if generator.seeded and not preview and self.proof is None:
            return False
        if generator.key == "text-filter" and not context.text():
            return False
        self.busy = True
        try:
            if generator.seeded and not preview:
                return self.studio.open(generator, context.choice)
            return self.studio.open(generator, context.choice, context)
        finally:
            self.busy = False

    def run(self, generator: Generator, action: Any) -> Outcome | None:
        """Run a generator button, apply what it returns and regenerate."""
        if self.closed or self.busy:
            return None
        self.settle()
        context = self.context()
        if context is None:
            return None
        self.busy = True
        try:
            outcome = self.studio.run(generator, action, context)
        finally:
            self.busy = False
        if outcome is None and not self.closed and generator.key == "saved-sample":
            self._report("")
        if outcome is not None and not self.closed:
            self._apply(generator, outcome)
            if generator.key == "text-filter":
                self._restore_filter()
            elif generator.key != "master-text" or outcome.items:
                self.regenerate()
            if outcome.status:
                self.studio.shell.set_status(outcome.status)
        return outcome


__all__ = ["OPEN", "SEED_ERROR", "GeneratorTab"]
