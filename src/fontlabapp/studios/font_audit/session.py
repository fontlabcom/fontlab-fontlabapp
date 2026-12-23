# this_file: src/fontlabapp/studios/font_audit/session.py
# SPDX-License-Identifier: Apache-2.0
"""Font Audit state: one catalogue read per refresh, previews, selection and the report backends.

What: ``Studio`` reads the current package into a ``_records.Catalogue`` on
``reload`` and re-runs every tab's view; ``preview`` shows glyph names in the
read-only TMetrics (``set_text``); ``select`` puts names in the Font window
through ``core.scripting.select_glyphs`` behind the originals' stale-font
guards; ``metrics`` reads the Overview master rows. Read-only for font data:
no edit, no history, no notify. Its only side effects are the originals':
Font-window selection, CSV files, the clipboard and the Case Coverage and
Smallcap Consistency windows. Qt-free.
Used by ``fontlabapp.studios.font_audit`` (app and tabs).
"""

from collections.abc import Callable
from typing import Any

from fontlabapp.core.scripting import (
    current_package,
    font_audit_backends,
    names_font_window_selection,
    select_glyphs,
)

from .. import _records
from . import model

APP = "Font Audit"
SHOWN_GLYPHS = 60
#: Failures shown in the status line instead of raised.
ERRORS = (
    AttributeError,
    TypeError,
    ValueError,
    TimeoutError,
    RuntimeError,
    ImportError,
    OSError,
)
REFRESH_FIRST = "Refresh the report before selecting glyphs."
STALE = "Activate the original font and refresh the report."


def selected_names() -> list[str]:
    """Font-window selection in font order; [] on a native read error (no current-glyph fallback)."""
    try:
        return list(names_font_window_selection())
    except (AttributeError, RuntimeError, TypeError):
        return []


def audit_catalogue(package: Any) -> _records.Catalogue:
    """Read in FontGate order, independent of legacy order and export policy."""
    import fontlab

    font = fontlab.CurrentFont()
    if font is None:
        raise ValueError(STALE)
    masters = tuple(package.masters)
    current = package.master
    records, labels = [], []
    for glyph in font.glyphs:
        record = _records._record(
            package, glyph.name, glyph.unicodes, masters, current, frozenset()
        )
        labels.append((glyph.name, int(glyph.mark or 0)))
        records.append(record)
    return model.AuditCatalogue(
        package.id,
        package.info.familyName,
        int(package.upm),
        current,
        masters,
        tuple(records),
        tuple(labels),
    )


def font_metrics(package: Any) -> list[tuple]:
    """Font Overview master rows: ``(master, ascender, caps, x-height, descender, kerning pairs)``."""
    import fontlab

    rows = []
    for master in package.masters:
        metrics = fontlab.FontMetrics(package, master)
        rows.append(
            (
                master,
                metrics.ascender,
                metrics.capsHeight,
                metrics.xHeight,
                metrics.descender,
                len(package.kerning(master)),
            )
        )
    return rows


class Studio:
    """Shared Font Audit state for one shell."""

    def __init__(
        self,
        shell: Any,
        *,
        font: Callable[[], Any] | None = None,
        package: Callable[[], Any] | None = None,
        bind_package: Callable | None = None,
        read: Callable[[Any], Any] | None = None,
        metrics: Callable[[Any], list] | None = None,
        selection: Callable[[], list[str]] | None = None,
        select: Callable[..., list[str]] | None = None,
        backends: Callable[[], Any] | None = None,
        case_metadata: Callable | None = None,
        case_preferred: Callable | None = None,
    ) -> None:
        import fontlabapp.fontui as fontui

        self.shell = shell
        self._font = font or fontui.current_font
        self.active = package or current_package
        self.bind_package = bind_package
        self.package = bind_package(self.active) if bind_package else self.active
        self.read = read or audit_catalogue
        self.metrics = metrics or font_metrics
        self.selection = selection or selected_names
        self._select = select or select_glyphs
        self.backends = backends or font_audit_backends
        self.case_metadata = case_metadata
        self.case_preferred = case_preferred
        self.catalogue: _records.Catalogue | None = None
        self.views: list[Callable[[], Any]] = []
        self.preview: Any = None
        self.preview_factory: Callable | None = None
        self.preview_id: Any = None

    def font(self) -> Any:
        return self._font()

    def say(self, text: str, tab: Any = None) -> None:
        """``tab`` is the page the text belongs to; by default the open one."""
        if tab is None:
            self.shell.set_status(text)
        else:
            self.shell.set_status(text, tab)

    def capture(self) -> None:
        """Read one fresh report snapshot, discarding the previous one on error."""
        self.catalogue = None
        self.failed = False
        try:
            package = self.package()
            if package is not None:
                result = self.read(package)
                self.check(package.id)
                self.catalogue = result
        except ERRORS as error:
            self.failed = True
            self.say(f"{APP}: {error}")

    def reload(self) -> _records.Catalogue | None:
        """Read the current package once and refresh every tab."""
        self.capture()
        for view in list(self.views):
            view()
        return self.catalogue

    def refresh(self) -> None:
        """Restore the current selection after the background reports finish."""
        if self.bind_package:
            self.package = self.bind_package(self.active)
        package = self.package()
        identity = package.id if package is not None else None
        if self.preview_factory and self.preview_id != identity:
            self.shell.preview_box.hide()
            if self.preview is not None:
                self.preview.close()
                self.preview = self.shell.preview = None
            self.preview = self.preview_factory(self.shell, self)
            if self.preview is not None:
                self.shell.set_preview(self.preview)
                self.shell.preview_box.show()
            self.preview_id = identity
        catalogue = self.reload()
        names = self.selection() if catalogue is not None else []
        if self.preview is not None:
            self.preview.set_text(model.preview_text(names[:SHOWN_GLYPHS]))
        if catalogue is None:
            return
        if len(names) > SHOWN_GLYPHS and self.preview is not None:
            self.say(f"Showing the first {SHOWN_GLYPHS} of {len(names)} selected glyphs.")
        else:
            self.say(f"{len(catalogue.records)} glyphs in the font. Selected: {len(names)}.")

    def show_glyphs(self, names: Any) -> None:
        """Show ``names`` in the TMetrics preview; never writes."""
        text = model.preview_text(names)
        if self.preview is not None and text:
            self.preview.set_text(text)

    def check(self, package_id: Any) -> None:
        """The originals' guard before a selection: a scan exists and its font is still current."""
        if package_id is None:
            raise ValueError(REFRESH_FIRST)
        package = self.package()
        if package is None or package.id != package_id:
            raise ValueError(STALE)

    def select(self, names: Any, package_id: Any, *, add: bool = False) -> list[str]:
        """Use the shared writer's non-clearing Add path for label groups."""
        if add:
            return list(self._select(list(names), package_id=package_id, add=True))
        return list(self._select(list(names), package_id=package_id))


__all__ = [
    "APP",
    "ERRORS",
    "REFRESH_FIRST",
    "STALE",
    "Studio",
    "font_metrics",
    "selected_names",
]
