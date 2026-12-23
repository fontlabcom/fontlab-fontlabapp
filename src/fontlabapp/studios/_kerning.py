# this_file: src/fontlabapp/studios/_kerning.py
# SPDX-License-Identifier: Apache-2.0
"""Shared state of Kerning Browser and Kerning Batch: package, masters, preview and the one writer.

What: ``Tool`` holds one shell's current package, its masters and the
current master (``package.master``, as the Scriptmix scripts read it), the
TMetrics preview and the kerning backends (``core.scripting.kerning_tool_backends``).
``reload`` re-reads the package and re-runs every tab's view; ``show_pair``
previews one pair on its master; ``write`` is the only write path: one
``fontlabapp.fontui.write_kerning`` call with ``expected=`` the snapshot the
plan was built from, one ``"<App>: <action> <subject>"`` Undo step
(Issue 235 §1.3/§1.4). Only changed masters are range-checked by the writer.
Tabs never call notify or ``fgGlyph``. Qt-free.
Used by ``fontlabapp.studios.kerning_browser`` and ``fontlabapp.studios.kerning_batch``.
"""

from collections.abc import Callable, Iterable, Sequence
from typing import Any
from unicodedata import bidirectional, category

import fontlabapp.fontui as fontui
from fontlabapp.core.scripting import (
    kerning_tool_backends,
    names_selected_names,
    select_glyphs,
)

NO_FONT = "Open a font first."
SHOWN_GLYPHS = 60  # initial text preview, as in Spacing Studio
#: Failures shown in the status line instead of raised.
ERRORS = (
    ValueError,
    TimeoutError,
    RuntimeError,
    ImportError,
    OSError,
    KeyError,
    TypeError,
    AttributeError,
)


def pair_text(left: str, right: str) -> str:
    """``"A  V"``: the two sides with two spaces, as the Scriptmix tables showed them."""
    return f"{left}  {right}"


def side_name(side: Any) -> str:
    """A legacy ``"@class"``/glyph string, or a typed ``(name, mode)`` side, as text."""
    if isinstance(side, tuple):
        name, mode = side
        return ("@" if mode == "groupMode" else "") + name
    return str(side)


def counts(per_master: dict[str, int]) -> str:
    """``"Regular 3 · Bold 0"``: every master of the plan with its count, as the originals printed it."""
    return " · ".join(f"{master} {n}" for master, n in per_master.items())


#: Unicode category of a letter or figure -> the glyph that shows the spacing beside it.
_NEIGHBOURS = {"Lu": "H", "Lt": "H", "Ll": "n", "Nd": "zero"}


def _codes(font: Any, name: str) -> list[int]:
    """Code points of ``name``, else of its base name before the first ``.``."""
    for key in (name, name.split(".", 1)[0]):
        found = list(getattr(font[key], "unicodes", ()) or ()) if key in font else []
        if found:
            return found
    return []


def in_context(font: Any, left: str, right: str, count: int = 2) -> str:
    """``"/H/H/A/V/H/H"``: a pair between ``count`` plain letters, in the notation of ``TText``.

    ``H``, ``n`` or ``zero`` follow the glyph they stand at; punctuation takes
    the letter of the other side. The pair stays alone in scripts without
    capitals and in right-to-left text, where such letters would mislead.
    """
    beside = []
    for name in (left, right):
        chars = [chr(code) for code in _codes(font, name)[:1]]
        if any(
            category(c) in ("Lo", "Lm", "Mn", "Mc", "Me")
            or bidirectional(c) in ("R", "AL", "AN")
            for c in chars
        ):
            return f"/{left}/{right}"
        plain = next((_NEIGHBOURS.get(category(c), "") for c in chars), "")
        styled = plain + name[name.index(".") :] if "." in name[1:] else plain
        beside.append(next((n for n in (styled, plain) if n and n in font), ""))
    before, after = beside[0] or beside[1], beside[1] or beside[0]
    if not before and "H" in font:
        before = after = "H"
    names = [*[before] * count, left, right, *[after] * count]
    return "".join(f"/{name}" for name in names if name)


class Tool:
    """One Kerning Browser or Kerning Batch window's shared state; tabs subscribe with ``views``."""

    def __init__(
        self,
        shell: Any,
        app: str,
        *,
        font: Callable[[], Any] | None = None,
        backends: Callable[[], Any] = kerning_tool_backends,
    ) -> None:
        self.shell = shell
        self.app = app
        self._font = font or fontui.current_font
        self._backends = backends
        self.package: Any = None
        self.masters: list[str] = []
        #: ``str(package.master)``; ``""`` while no font is open.
        self.current = ""
        self.views: list[Callable[[], None]] = []
        self.preview: Any = None
        self.preview_factory: Callable[[], Any] | None = None
        #: True: a pair is shown between plain letters and the first one at once.
        self.in_context = False
        self._again: Callable[[str], None] | None = None
        self._labels: bool | None = None  # the names of the masters at the lines
        self.status = ""
        #: The panel that is reading now; see ``Panel.speaking``.
        self.speaker: Any = None

    def say(self, text: str) -> None:
        """Show ``text`` in the shell status line, unless a hidden panel says it."""
        self.status = text
        if self.speaker is None or not self.speaker.hidden():
            self.shell.set_status(text)

    def backends(self) -> Any:
        return self._backends()

    def font(self) -> Any:
        return self._font()

    def reload(self) -> None:
        """Re-read the current package and its masters (no writes), then refresh every view.

        A failure (for example a font closed under the tool) is shown in the
        status line; it never escapes the Refresh slot or skips the other views.
        """
        try:
            self.package = self.shell.package()
            masters = (
                [] if self.package is None else [str(m) for m in self.package.masters]
            )
            current = "" if self.package is None else str(self.package.master)
            problem = NO_FONT if self.package is None else ""
        except ERRORS as error:
            self.package, masters, current, problem = (
                None,
                [],
                "",
                f"{self.app}: {error}",
            )
        self.masters, self.current = masters, current
        if (
            problem in ("", NO_FONT)
            and self.preview is None
            and self.preview_factory is not None
        ):
            self.preview = self.preview_factory()
            if self.preview is not None:
                self.shell.set_preview(self.preview)
        if problem:
            self.say(problem)
        for view in list(self.views):
            try:
                view()
            except ERRORS as error:
                self.say(f"{self.app}: {error}")
        if problem:
            self.say(problem)

    def scope(self, all_masters: bool) -> list[str]:
        """The current master alone, or every master."""
        if not self.masters:
            return []
        return list(self.masters) if all_masters else [self.current]

    def selected_names(self) -> list[str]:
        """Font-window selection, unique, in selection order."""
        return list(dict.fromkeys(names_selected_names()))

    def select(self, names: Iterable[str]) -> int:
        """Select ``names`` in the Font window of this tool's package; return how many."""
        names = list(names)
        if self.package is None:
            raise ValueError(NO_FONT)
        select_glyphs(names, package_id=self.package.id)
        return len(names)

    def show_pair(self, left: str, right: str, master: str | None = None) -> None:
        """Preview a pair on ``master``; a ``@class`` side shows its first member."""
        if self.preview is None or not left or not right:
            return
        if self.in_context and self._draws_lines():
            self.show_pairs([(left, right)], [master])
            return
        self._again = lambda name: self.show_pair(left, right, name)
        first, second = self._member(left, master), self._member(right, master)
        if first is None or second is None:
            return
        self.preview.set_text(f"/{first}/{second}")
        if master:
            self.preview.set_layer(master)
        if not left.startswith("@") and not right.startswith("@"):
            self.preview.highlight_pair(left, right)

    def _draws_lines(self) -> bool:
        """True for a ``TText``; some windows and tests give another preview."""
        return getattr(type(self.preview), "has_bar", None) is True

    def show_pairs(self, pairs: Sequence[tuple], masters: Sequence[Any]) -> None:
        """Preview ``pairs`` between plain letters, one line for each master.

        A ``@class`` side shows the first member it has in the first master.
        """
        from fontlabapp.ui import Line

        if not self._draws_lines() or self.package is None:
            return
        try:
            font = self.font()
            snapshot = None  # it reads every pair of every master, so only for classes
            if any(side.startswith("@") for pair in pairs for side in pair):
                snapshot = fontui.kerning_snapshot(self.package)
        except ERRORS as error:
            self.say(f"Cannot preview the kerning. {error}")
            return
        shown = []
        for pair in pairs:
            names = [self._member(side, masters[0], snapshot) for side in pair]
            if all(names):
                shown.append(names)
        if not shown:
            return
        self._again = lambda name: self.show_pairs(pairs, [name])
        gap = "/space" if "space" in font else ""
        count = 2 if len(shown) == 1 else 1
        text = gap.join(in_context(font, *names, count) for names in shown)
        # The row below the preview names the master of a single line. The View menu
        # stays as the user left it while the number of lines stays one or several.
        if self._labels is not (len(masters) > 1):
            self._labels = len(masters) > 1
            self.preview.set_style(labels=self._labels, mode="text")
        self.preview.set_lines([Line(text, layer=master) for master in masters])
        self.preview.highlight_pair(*shown[0])

    def show_glyph(self, name: str, master: str | None = None) -> None:
        """Preview one glyph on ``master`` or on the current one."""
        if self.preview is None or self.package is None:
            return
        self._again = lambda layer: self.show_glyph(name, layer)
        master = master or self.current
        if self._draws_lines():  # one read of the font; the two calls below need two
            from fontlabapp.ui import Line

            self.preview.set_lines([Line(f"/{name}", layer=master)])
            return
        self.preview.set_text(f"/{name}")
        self.preview.set_layer(master)

    def show_master(self, master: str) -> None:
        """Show the same pairs or glyph on ``master``: the user clicked its name."""
        if self._again is not None:
            self._again(master)

    def _member(
        self, side: str, master: str | None, snapshot: Any = None
    ) -> str | None:
        if not side.startswith("@"):
            return side
        if snapshot is None and self.package is not None:
            snapshot = fontui.kerning_snapshot(self.package)
        groups = (
            snapshot.groups.get(master or self.current, {})
            if snapshot is not None
            else {}
        )
        members = groups.get(side[1:], ((), ""))[0]
        return next(iter(members), None)

    def write(self, action: str, subject: str, edits: dict, expected: Any) -> bool:
        """Write ``edits`` (``{master: {pair: value or None}}``) as one Undo step; refusals go to the status line."""
        label = f"{self.app}: {action} {subject}"
        edits = {master: changes for master, changes in edits.items() if changes}
        if self.package is None or expected is None:
            raise ValueError(NO_FONT)
        if not edits:
            raise ValueError("Nothing to apply; use Refresh.")
        self.shell.package()
        try:
            return bool(
                fontui.write_kerning(self.package, edits, label, expected=expected)
            )
        except RuntimeError as error:
            raise RuntimeError(
                f"{error} Some changes may remain. Use Edit > Undo."
            ) from error


__all__ = ["ERRORS", "NO_FONT", "Tool", "counts", "in_context", "pair_text", "side_name"]
