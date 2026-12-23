# this_file: src/fontlabapp/fontui/background_tools.py
# SPDX-License-Identifier: Apache-2.0
"""Background Tools pages share a plain-text preview and the studio footer."""

from typing import Any

from PythonQt import QtGui

from fontlabapp.core import edit_guards, scripting
from fontlabapp.fontui.fly_page import FlyPage
from fontlabapp.masters.background import broadcast, outline, transform
from fontlabapp.masters.layers.writer import plural
from fontlabapp.qt.compact import compact_layout, frameless
from fontlabapp.qt.help import set_help
from fontlabapp.qt.properties import value


class _Page(FlyPage):
    def __init__(self, shell: Any) -> None:
        super().__init__(shell.tabs)
        self.shell = shell
        self.plan = None
        self.output = frameless(QtGui.QPlainTextEdit(self.widget))
        self.output.setReadOnly(True)
        self.output.setMinimumWidth(360)  # a report line without wrapping
        set_help(
            self.output,
            "Preview",
            "Review the affected backgrounds and any skipped layers before applying.",
        )
        self.row = compact_layout(QtGui.QHBoxLayout(), margin=0)
        self.process.addLayout(self.row)
        self.controls()
        self.row.addStretch(1)
        self.process.addWidget(self.output, 1)
        if "inputs" in self.areas:
            self.inputs.addStretch(1)
        shell.set_actions(
            self,
            refresh=self.preview,
            apply=self.apply,
            ready=lambda: self.plan is not None,
            apply_label=self.action,
        )

    def choice(
        self, name: str, items: tuple[str, ...], help_text: str, row: Any = None
    ) -> Any:
        label = QtGui.QLabel(name, self.widget)
        box = QtGui.QComboBox(self.widget)
        box.addItems(list(items))
        row = self.row if row is None else row
        row.addWidget(label)
        row.addWidget(box)
        set_help(box, name, help_text, label)
        self.connect(box.currentIndexChanged, self.invalidate)
        return box

    def masters(self, help_text: str) -> None:
        """The master choice is what the tool works on: the left area."""
        line = QtGui.QHBoxLayout()
        self.inputs.addLayout(line)
        self.scope = self.choice(
            "Scope", ("Current master", "All masters"), help_text, line
        )

    def invalidate(self, *args: Any) -> None:
        self.plan = None
        self.output.clear()
        self.shell.set_status("Settings changed. Press Refresh.")

    def activate(self) -> None:
        set_help(
            self.shell.apply_button,
            self.action,
            self.help_text + " Undo with Edit > Undo.",
        )
        if self.plan is None:
            self.preview()
        else:
            self.shell.set_status(self.preview_status)

    def package(self) -> Any:
        package = self.shell.package()
        if package is None:
            raise ValueError("Open a font first.")
        return package

    def preview(self) -> None:
        previous, self.plan = self.plan, None
        try:
            package = self.package()
            plan, text, count = self.read(package, previous)
            self.output.setPlainText(text)
            self.package_id = package.id
            self.plan = plan
            self.preview_status = (
                f"{plural(count, 'layer')} will change."
                if count
                else "Nothing to change."
            )
            self.shell.set_status(self.preview_status)
        except Exception as error:  # noqa: BLE001 - tab activation is a Qt signal
            self.output.clear()
            self.shell.set_status(str(error))

    def apply(self) -> None:
        plan, self.plan = self.plan, None
        if plan is None:
            return
        self.shell.set_status("Applying changes…")
        try:
            package = self.package()
            if package.id != self.package_id:
                raise ValueError("The font changed. Refresh the selection.")
            message = self.write(package, plan)
        except broadcast.WrongWindow as error:
            self.plan = plan
            self.shell.set_status(str(error))
            return
        except (
            ValueError,
            RuntimeError,
            TimeoutError,
            TypeError,
            LookupError,
        ) as error:
            self.output.clear()
            self.shell.set_status(str(error))
            return
        self.output.setPlainText(message)
        self.shell.set_status(str(message).partition("\n")[0])  # the result

    def close(self) -> None:
        self.plan = None
        super().close()


class Copy(_Page):
    """Copy the selected foregrounds to their own backgrounds."""

    action = "Copy"
    help_text = "Copies the listed outlines to their backgrounds in the chosen masters."

    def controls(self) -> None:
        self.masters(
            "Copy the selected glyphs in the current master or in every master."
        )
        self.mode = self.choice(
            "Mode",
            outline.MODES,
            "Replace removes existing background contours and components. Add keeps them.",
        )

    def read(self, package: Any, previous: Any) -> tuple[Any, str, int]:
        names = scripting.names_selected_names()
        if not names:
            raise ValueError("Select glyphs in the Font window, then press Refresh.")
        options = (
            names,
            bool(value(self.scope, "currentIndex")),
            not value(self.mode, "currentIndex"),
        )
        rows = outline.plan(package, *options)
        count = sum(not row.note for row in rows)
        lines = []
        for row in rows:
            detail = (
                row.note
                or f"{plural(row.outline, 'outline contour')}, background {outline.mask_cell(row)} → {row.mask_after}"
            )
            lines.append(f"{row.glyph.name} ({row.master}) — {detail}")
        return ((*options, rows) if count else None), "\n".join(lines), count

    def write(self, package: Any, plan: Any) -> str:
        if scripting.names_selected_names() != plan[0]:
            raise ValueError("The selection changed. Press Refresh to preview again.")
        result = outline.apply(package, *plan)
        text = (
            f"Copied {plural(result['contours'], 'contour')} to "
            f"{plural(result['layers'], 'background')} in {plural(result['glyphs'], 'glyph')}."
        )
        if result["created"]:
            text += f" Created {plural(result['created'], 'background')}."
        if result["mismatches"]:
            text += " Did not read back as planned: " + ", ".join(result["mismatches"])
        return edit_guards.append_note(text, result)


class Selection(_Page):
    """Keep the Glyph window preview available when switching to the Font window."""

    action = "Replace backgrounds"
    help_text = (
        "Replaces existing backgrounds with the selected contours for every editable glyph "
        "in the current master by default. Choose All masters to replace them in every master. "
        "Switch to the Font window before applying."
    )

    def invalidate(self, *args: Any) -> None:
        self.preview()

    def controls(self) -> None:
        self.masters(self.help_text)

    def read(self, package: Any, previous: Any) -> tuple[Any, str, int]:
        plan = broadcast.preview(
            previous, all_masters=bool(value(self.scope, "currentIndex"))
        )
        return plan, "\n".join((plan.summary(), *plan.skipped[3:])), len(plan.rows)

    def write(self, package: Any, plan: Any) -> str:
        disclosure = {"pending_note": "", "pending_updates": ()}
        try:
            return broadcast.replace_backgrounds(plan, disclosure=disclosure)
        except RuntimeError as error:
            raise RuntimeError(
                edit_guards.append_note(str(error), disclosure)
            ) from error


class Transform(_Page):
    """Scale around the origin or move horizontally, one action per preview."""

    action = "Transform"
    help_text = "Scales or shifts the listed backgrounds, including components and anchors that belong to a separate background."

    def controls(self) -> None:
        self.mode = self.choice(
            "Action",
            ("Scale", "Shift"),
            "Scale about the origin or move horizontally. Only selected layers with backgrounds change.",
        )
        self.amount = QtGui.QLineEdit("100", self.widget)
        self.amount.setFixedWidth(76)
        self.unit = QtGui.QLabel("%", self.widget)
        self.row.addWidget(self.amount)
        self.row.addWidget(self.unit)
        set_help(
            self.amount,
            "Amount",
            "Enter a positive percentage or a shift in font units. Positive shifts move right, negative shifts move left.",
            self.unit,
        )
        self.connect(self.amount.textChanged, self.invalidate)
        self.connect(self.mode.currentIndexChanged, self.change_action)
        self.connect(self.amount.returnPressed, self.preview)

    def change_action(self, index: int) -> None:
        self.unit.setText("units" if index else "%")
        self.amount.setText("0" if index else "100")

    def read(self, package: Any, previous: Any) -> tuple[Any, str, int]:
        plan = transform.preview(
            value(self.mode, "currentText"), value(self.amount, "text")
        )
        return plan, plan.summary(), len(plan.targets)

    def write(self, package: Any, plan: Any) -> str:
        return transform.apply(plan)
