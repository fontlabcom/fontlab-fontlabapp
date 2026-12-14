# this_file: src/fontlabapp/fontui/core_pythonqt_labs/profiles/glyph_coverage_grid.py
# SPDX-License-Identifier: Apache-2.0
"""What: Inspect Unicode coverage as a sixteen-column grid of glyph names.
How: Group every captured Unicode assignment into rows of sixteen scalars.
Keep all names when several glyphs share a scalar. Leave absent cells blank.
Why: A name grid reveals gaps and collisions without substituting font previews.
Usage: Open a font and Refresh. Combine each row label with the column digit.
Copy or export JSON to record the complete coverage grid.
Benefit: Locate duplicate assignments and missing positions during font review.
Requires: FontLab 9, Python 3.11, Fly and App glyph_catalog, draft_signals and
qt_properties. Refresh stages results before replacing the visible grid.

Independent rewrite of the Qt pixelator example idea. Based on the author's own FontLab sample,
Apache-2.0.
Historical source: rescued/part2/ports/itemviews/pyqt-official/pixelator-d50ad6638357e669.py
SHA256: 9b8e6b6e8c542817876e897eef2d9d5a503c40eea8486dc6ef975621e123444c
Historical source: rescued/part3/pyqt-official-ports/ports/itemviews/pyqt-official/pixelator-d50ad6638357e669.py
SHA256: dcffd1f6ddaf3cbbe1b72fa90816d42892ce5abccf5ff0098e7e5cc50c9270bb
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

Rows = tuple[tuple[str, ...], ...]
_PANELS: list[Any] = []


def checked(text: str) -> str:
    """Refuse characters which PythonQt can replace during text conversion."""
    for char, name in (
        ("\0", "NUL"),
        ("\r", "CR"),
        ("\u00a0", "NBSP; replace with a normal space"),
        ("\u2028", "line separator"),
        ("\u2029", "paragraph separator"),
    ):
        if char in text:
            raise ValueError(f"Refuse {name} in text.")
    text.encode("utf-8")
    return text


TITLE = "Glyph Coverage Grid"
HEADERS = (
    "Block",
    "0",
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    "A",
    "B",
    "C",
    "D",
    "E",
    "F",
)
HELP = "Open a font and Refresh. Combine each row label with the column digit."


def build_rows(rows: Rows) -> Rows:
    """Group every Unicode assignment into sparse rows of sixteen scalars."""
    assigned: dict[int, list[str]] = {}
    for name, unicodes, _modified in rows:
        for token in unicodes.split():
            if not token.startswith("U+"):
                raise ValueError("Invalid Unicode token.")
            code = int(token[2:], 16)  # noqa: FURB166 - U+ is not an integer prefix
            if not 0 <= code <= 0x10FFFF or 0xD800 <= code <= 0xDFFF:
                raise ValueError("Invalid Unicode scalar.")
            assigned.setdefault(code, []).append(name)
    blocks = sorted({code // 16 for code in assigned})
    return tuple(
        (
            f"U+{block * 16:04X}",
            *(
                " / ".join(assigned.get(block * 16 + column, ()))
                for column in range(16)
            ),
        )
        for block in blocks
    )


def report(rows: Rows) -> str:
    """Export exactly the displayed summary columns and rows."""
    return (
        json.dumps(
            {"columns": HEADERS, "rows": build_rows(rows)}, ensure_ascii=True, indent=2
        )
        + "\n"
    )


def show(
    qt: Any,
    parent: Any = None,
    capture: Callable[[], Any] | None = None,
    *,
    embedded: bool = False,
) -> Any:
    """Open through the existing host. Keep exact callback and model owners."""
    import fly.ap.core.signals.scope as signals
    import fly.ap.qt.properties as properties

    if capture is None:
        import fly.ap.glyphs.catalog.model as catalogue

        capture = catalogue.capture
    from fontlabapp.fontui.core_pythonqt_labs.profiles import table_sorting

    gui, core = qt.QtGui, qt.QtCore

    class Panel(gui.QWidget):
        """Own controls and stage captures before replacing visible results."""

        def __init__(self) -> None:
            gui.QWidget.__init__(
                self,
                parent,
                core.Qt.WindowFlags(core.Qt.Tool | core.Qt.WindowStaysOnTopHint),
            )
            self.embedded = embedded
            self.snapshot: Rows = ()
            self.owned_model: Any = None
            self.capture_font = capture
            self._capture = lambda: self.capture_font()
            self.setWindowTitle(TITLE)
            self.setAttribute(core.Qt.WA_QuitOnClose, False)
            self.resize(820, 540)
            self.stack = gui.QVBoxLayout(self)
            self.stack.setContentsMargins(16, 16, 16, 16)
            self.stack.setSpacing(8)
            self.status_line = gui.QLabel(HELP, self)
            self.status_line.setTextFormat(core.Qt.PlainText)
            self.status_line.setWordWrap(True)
            self.stack.addWidget(self.status_line)
            self.scope = signals.Scope(
                lambda error: self.status_line.setText(str(error))
            )

        def populate(self) -> None:
            """Connect only after the module retains this window for cleanup."""
            self.scope.connect(
                self.destroyed,
                lambda *args: self.destroyed_owner(),
                closing=True,
                retry=True,
            )
            self.table_view = gui.QTableView(self)
            self.stack.addWidget(self.table_view)
            self.action_strip = gui.QHBoxLayout()
            self.stack.addLayout(self.action_strip)
            self.button("Refresh", self.refresh)
            self.export_field = gui.QLineEdit(self)
            self.export_field.setPlaceholderText("Absolute NEW report path")
            self.stack.addWidget(self.export_field)
            self.button("Copy Report", self.copy_report)
            self.button("Export New", self.export_report)
            self.button("Close", lambda: self.close(), closing=True)

        def button(
            self, label: str, action: Callable[[], Any], *, closing: bool = False
        ) -> None:
            """Own a plain callback that accepts native clicked(bool)."""
            control = gui.QPushButton(label, self)
            self.action_strip.addWidget(control)
            self.scope.connect(
                control.clicked, lambda *args: action(), closing=closing, retry=closing
            )

        def stage(self, display: Rows) -> Any:
            """Build one model per capture. Cell edits never call this function."""
            model = gui.QStandardItemModel(self)
            try:
                model.setHorizontalHeaderLabels(list(HEADERS))
                for row in display:
                    cells = []
                    for column, text in enumerate(row):
                        item = gui.QStandardItem(checked(text))
                        item.setEditable(False)
                        cells.append(item)
                    model.appendRow(cells)
            except Exception:
                model.deleteLater()
                raise
            return model

        def install(self, model: Any) -> None:
            """Swap a complete model, then release its obsolete selection owner."""
            old = self.owned_model
            selection = self.table_view.selectionModel()
            if self.embedded:
                table_sorting.install(self, self.table_view, model, qt, numeric=(0,))
            else:
                self.table_view.setModel(model)
            self.owned_model = model
            if (
                selection is not None
                and selection is not self.table_view.selectionModel()
            ):
                selection.deleteLater()
            if old is not None:
                old.deleteLater()

        def refresh(self) -> None:
            """Capture first. A failed read or model build keeps the prior result."""
            rows = tuple(
                tuple(checked(cell) for cell in row) for row in self._capture().rows
            )
            model = self.stage(build_rows(rows))
            self.install(model)
            self.snapshot = rows
            self.status_line.setText(f"Captured {len(rows)} glyphs.")

        def copy_report(self) -> None:
            """Copy the complete report. Refuse a missing capture."""
            if self.owned_model is None:
                raise ValueError("Refresh first.")

            gui.QApplication.clipboard().setText(checked(report(self.snapshot)))
            self.status_line.setText("Report copied.")

        def export_report(self) -> None:
            """Validate before creating an exclusive UTF-8 output file."""
            if self.owned_model is None:
                raise ValueError("Refresh first.")

            content = checked(report(self.snapshot))
            path = Path(str(properties.value(self.export_field, "text"))).expanduser()
            if not path.is_absolute():
                raise ValueError("Enter an absolute new report path.")
            with path.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(content)

            self.status_line.setText("Report exported.")

        def destroyed_owner(self) -> None:
            """Fence retained callbacks when the native parent destroys the panel."""
            self.scope.finish(destroyed=True)
            if self in _PANELS:
                _PANELS.remove(self)

        def closeEvent(self, event: Any) -> None:
            """Contain cleanup failures and retain ownership for a Close retry."""
            try:
                if not self.scope.finish():
                    event.ignore()
                    return
                if hasattr(self, "table_view"):
                    self.table_view.setItemDelegate(None)
                    self.table_view.setModel(None)
                if self.owned_model is not None:
                    self.owned_model.deleteLater()
                    self.owned_model = None
            except Exception as error:  # noqa: BLE001 - contain native cleanup errors
                self.status_line.setText(f"Close paused: {error}. Retry window Close.")
                event.ignore()
                return
            if self in _PANELS:
                _PANELS.remove(self)
            event.accept()
            self.deleteLater()

    panel = Panel()
    _PANELS.append(panel)
    try:
        panel.populate()
    except Exception:
        panel.close()
        raise
    try:
        panel.refresh()
    except (ValueError, RuntimeError, TimeoutError) as error:
        panel.status_line.setText(str(error))
    if not embedded:
        panel.show()
    return panel


def main() -> None:
    """Use FontLab's application, main window and lazy Fly namespaces."""
    from fly import fl, qt

    show(qt, fl.MainWindow())


def build(parent: Any) -> Any:
    """Build this retained workflow inside its lab tab."""
    from fly import qt

    return show(qt, parent, embedded=True)
