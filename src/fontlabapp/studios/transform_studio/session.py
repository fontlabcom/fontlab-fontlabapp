# this_file: src/fontlabapp/studios/transform_studio/session.py
# SPDX-License-Identifier: Apache-2.0
"""Studio state shared by Transform Studio and Align & Nudge: reads, plans, ghost and one-step writes.

What: ``Studio`` keeps the glyph list, the preview master and the last plan.
``plan`` reads each named glyph's explicit layer on the chosen masters
(``flGlyph.findLayer``; never ``fgGlyph``), snapshots it with
``native.snapshot`` and runs ``planner(name, master, snapshot)``. Missing,
auto, locked, planner-noted and hinted layers are skipped with a note; hinted layers
are written only when the user ticks "Edit hinted layers anyway" or runs
"Remove PostScript hints" (``fontui.remove_hints``). ``ghost`` simulates the
plan for the preview glyph and draws it with ``preview.set_overlay``.
``apply`` writes every pending layer through ``AppShell.history`` as one
``"<App>: <action> <subject>"`` Undo step on those explicit layers, then reads
every layer back with ``geometry.verify``; a difference is reported as
"Partly applied", never as success.
Why: Contract §1.3/§1.4. Read-only paths (``plan``, ``ghost``) never open
history. ``APP`` is a class attribute so ``fontlabapp.studios.align_nudge``
reuses this class with its own name and labels.
"""

from collections.abc import Callable, Sequence
from typing import Any, NamedTuple

from fontlabapp.core.sharing import _locked_outline
import fontlabapp.fontui as fontui
from fontlabapp.core import linked_metrics as links
from fontlabapp.core import edit_guards, scripting, sharing
from fontlabapp.studios._kerning_ui import get

from . import APP, geometry, native
from .geometry import Change, plural

NO_FONT = "Open a font first."
NO_GLYPHS = "Choose glyphs first: type names or use the font selection."
MISSING_NOTE = "no layer in this master"
AUTO_NOTE = "auto layer, skipped"
HINT_NOTE = " Tick Edit hinted layers anyway or use Remove PostScript hints first."
ROUNDING_NOTE = "Check Preferences > Rounding."
ERRORS = (ValueError, KeyError, TypeError, IndexError, RuntimeError, ZeroDivisionError)
Planner = Callable[[str, str, geometry.Layer], "list[Change] | str"]


def _selected(shape: geometry.Shape) -> bool:
    if shape.component:
        return shape.selected
    return any(n.selected for c in shape.contours for n in c.nodes)


class Row(NamedTuple):
    """One glyph layer of a plan: its snapshot, its changes and a skip note."""

    glyph: str
    master: str
    snap: geometry.Layer | None
    changes: tuple[Change, ...]
    note: str
    attached: tuple[tuple[int, int, str], ...] = ()  # (shape index, native id, why it stays)

    @property
    def steps(self) -> tuple:
        return tuple(
            step for change in self.changes if change.edit for step in change.edit
        )

    @property
    def has_selection(self) -> bool:
        """A free component or node can be selected even when it needs no move."""
        return self.snap is not None and any(map(_selected, self.snap.shapes))

    @property
    def blocked(self) -> bool:
        return not self.note and any(change.problem for change in self.changes)

    @property
    def _executable(self) -> bool:
        return not self.note and not self.blocked and bool(self.steps)

    def _owners(self) -> tuple[geometry.Shape, ...]:
        indices = dict.fromkeys(
            step[1] for step in self.steps if step[0] in ("shape", "node", "remove")
        )
        return tuple(self.snap.shapes[i] for i in indices) if self.snap else ()


def _movable_selection(
    package: Any, glyph: Any, layer: Any, snap: geometry.Layer, changes: Any = None
) -> tuple[geometry.Layer | None, tuple[tuple[int, int, str], ...]]:
    """Exclude the components that must stay before computing the selection bounds."""
    selected = [s for s in layer.shapes if s.isComponent and s.selected]
    kept = scripting._kept_components(package, glyph, layer, selected, changes)
    if kept is None:
        return None, ()
    shapes = list(snap.shapes)
    omitted = []
    for i, shape in enumerate(shapes):
        if shape.component and shape.selected and shape.component_id in kept:
            shapes[i] = shape._replace(selected=False)
            omitted.append((i, shape.component_id, kept[shape.component_id]))
    return snap._replace(shapes=tuple(shapes)), tuple(omitted)


def _auto_master(glyph: Any) -> str:
    """History refuses every layer of an automatic owner, even explicit siblings."""
    for layer in glyph.layers:
        if layer.autoLayer:
            return str(getattr(layer, "name", "") or "automatic layer")
    return ""


def _protected_note(layer: Any, *, check_shapes: bool = True) -> str:
    """Keep automatic or locked outlines out of the plan and history."""
    if layer.autoLayer:
        return AUTO_NOTE
    if layer.isLocked:
        return "locked layer"
    if check_shapes and _locked_outline(layer):
        return "locked shape"
    return ""


def no_change(rows: Sequence[Row]) -> str:
    """Keep distinct planner explanations when there is nothing to write."""
    return (
        " ".join(dict.fromkeys(r.note for r in rows if r.snap and r.note and not r.steps))
        or "no change."
    )


def _skipped(rows: Sequence[Row]) -> str:
    notes = [
        f"{row.glyph} ({row.master}): {row.note.removesuffix(', skipped')}"
        for row in rows
        if row.note and (row.steps or row.snap is None)
    ]
    return " Skipped: " + "; ".join(notes) if notes else ""


def _selection() -> list[str]:
    from fontlabapp.core.scripting import names_selected_names

    return names_selected_names()


def _metrics(package: Any, master: str) -> Any:
    import fontlab

    return fontlab.FontMetrics(package, master)


class Studio:
    """Shared state of one studio window; tabs subscribe with ``views``."""

    APP = APP

    def __init__(self, shell: Any, *, font: Callable[[], Any] | None = None,
                 selection: Callable[[], list[str]] | None = None,
                 metrics: Callable[[Any, str], Any] | None = None) -> None:  # fmt: skip
        self.shell = shell
        self._font = font or fontui.current_font
        self._selection = selection or _selection
        self._metrics = metrics or _metrics
        self.masters: list[str] = []
        self.current: str | None = None
        self.master: str | None = None
        self.glyphs: list[str] = []
        self.rows: list[Row] = []
        self._scope: tuple = ()
        self.views: list[Callable[[], None]] = []
        self.preview: Any = None
        self.shown: str | None = None  # the glyph in the preview
        self.status = ""

    def say(self, text: str) -> None:
        self.status = text
        self.shell.set_status(text)
        links.tooltip(getattr(self.shell, "status", None), ())

    # Reads -----------------------------------------------------------------
    def font(self) -> Any:
        return self._font()

    def reload(self) -> None:
        """Re-read the masters (no writes), then refresh every view."""
        package = self.shell.package()
        if package is None:
            self.masters, self.current = [], None
            self.say(NO_FONT)
        else:
            self.masters = [str(name) for name in package.masters]
            self.current = str(package.master)
        if self.master not in self.masters:
            self.master = self.current
        self._refresh()
        if self.shown is None:  # the window opens with the first glyph
            self.show_glyph(self.glyphs[0] if self.glyphs else None)

    def choose_master(self, name: str | None) -> None:
        self.master = name
        self.show_glyph(self._shown())

    def _shown(self) -> str | None:
        """The glyph in the preview while it is a target or a result, else the first one."""
        if self.shown in self.glyphs or any(r.glyph == self.shown for r in self.rows):
            return self.shown
        return self.glyphs[0] if self.glyphs else None

    def show_glyph(self, name: str | None) -> None:
        """Load ``name`` on the chosen master in the TGlyph preview and clear the ghost (read-only)."""
        if self.preview is not None and name and self.master:
            self.shown = name
            self.preview.load(name, self.master)
            self.preview.set_overlay(None)

    def set_glyphs(self, names: Sequence[str]) -> None:
        self.glyphs = list(dict.fromkeys(n for n in names if n))

    def use_selection(self) -> list[str]:
        self.set_glyphs(self._selection())
        return self.glyphs

    def package(self) -> Any:
        package = self.shell.package()
        if package is None:
            raise ValueError(NO_FONT)
        return package

    def native_glyph(self, name: str) -> Any:
        glyph = self.package().findName(name)
        if glyph is None or getattr(glyph, "isNull", False):
            raise ValueError(f"Glyph {name} is not in the font.")
        return glyph

    def layer(self, name: str, master: str) -> Any:
        """The live layer of ``name`` on ``master``, or None."""
        layer = self.native_glyph(name).findLayer(master)
        return None if layer is None or getattr(layer, "isNull", False) else layer

    def targets(self, all_masters: bool) -> list[str]:
        if not self.masters or self.master is None:
            raise ValueError(NO_FONT)
        if all_masters and list(map(str, self.package().masters)) != self.masters:
            raise ValueError("The masters changed. Refresh and preview again.")
        return list(self.masters) if all_masters else [self.master]

    def _names(self, names: Sequence[str] | None) -> list[str]:
        chosen = list(names) if names is not None else list(self.glyphs)
        if not chosen:
            raise ValueError(NO_GLYPHS)
        return chosen

    def x_height(self, master: str) -> float:
        return float(self._metrics(self.package(), master).xHeight)

    def italic_angle(self) -> float:
        """The current master's italic angle (``package.italicAngle_value``)."""
        return float(getattr(self.package(), "italicAngle_value", 0) or 0)

    def italic_angles(self, masters: Sequence[str]) -> dict[str, float]:
        """{master: italic angle}; switches the current master briefly and always restores it."""
        package = self.package()
        current, angles = package.master, {}
        try:
            for master in masters:
                if package.master != master:
                    package.setMaster(master)
                angles[master] = float(package.italicAngle_value)
        finally:
            if package.master != current:
                package.setMaster(current)
        return angles

    def snapshot(self, name: str, master: str) -> geometry.Layer | None:
        layer = self.layer(name, master)
        return None if layer is None else native.snapshot(layer)

    # Planning (read-only) ----------------------------------------------------
    @sharing.sharing_operation()  # one component-user count per planning pass
    def plan(self, planner: Planner, names: Sequence[str] | None = None, *, all_masters: bool = False,
             masters: Sequence[str] | None = None, allow_hinted: bool = False, selected_components: bool = False,
             whole_layer: bool = False) -> list[Row]:  # fmt: skip
        """Plan ``planner(name, master, snapshot)`` for each glyph layer; skipped layers carry a note."""
        edit_guards.require_foreground()
        chosen = self._names(names)
        targets = list(masters) if masters is not None else self.targets(all_masters)
        autos = {name: _auto_master(self.native_glyph(name)) for name in chosen}
        bases = scripting._LayerPlans()

        def plan_row(name: str, master: str) -> Row:
            if autos[name]:
                return Row(name, autos[name], None, (), AUTO_NOTE)
            glyph, layer = self.native_glyph(name), self.layer(name, master)
            if layer is None:
                return Row(name, master, None, (), MISSING_NOTE)
            if note := _protected_note(layer, check_shapes=False):
                return Row(name, master, None, (), note)
            if whole_layer and (
                note := scripting._composite_note(self.package(), glyph, layer, bases.changes)
            ):
                return Row(name, master, None, (), note)
            snap = native.snapshot(layer)
            attached = ()
            if selected_components and any(s.component and s.selected for s in snap.shapes):
                snap, attached = _movable_selection(
                    self.package(), glyph, layer, snap, bases.changes
                )
                if snap is None:
                    return Row(name, master, None, (), scripting.UNKNOWN_NOTE)
            result = planner(name, master, snap)
            if isinstance(result, str):
                return Row(name, master, snap, (), result, attached)
            row = Row(name, master, snap, tuple(result), "", attached)
            # Selection planners can reject a locked owner before emitting steps.
            if any(shape.locked for shape in row._owners()) or (
                row.blocked and any(s.locked and _selected(s) for s in snap.shapes)
            ):
                return Row(name, master, None, (), "locked shape")
            if row.steps and not allow_hinted:
                hinted = fontui.layer_is_hinted(layer)
                if hinted:
                    row = row._replace(note=hinted.text() + HINT_NOTE)
            return row

        bases.start(plan_row, lambda row: row._executable, chosen)
        rows = []
        for name in chosen:
            for master in targets[:1] if autos[name] else targets:
                rows.append(bases.result(name, master))
        self.rows = rows
        self._scope = (
            getattr(self.package(), "id", None),
            all_masters,
            selected_components,
            allow_hinted,
        )
        return rows

    def attachments(self) -> tuple:
        """Bind the proposed edits to their owners, ignoring untouched shapes."""
        return self._scope, tuple(
            row._replace(snap=row.snap._replace(shapes=row._owners()))
            for row in self.rows if row.snap and row._executable
        )

    def ghost(self, rows: Sequence[Row]) -> geometry.Overlay | None:
        """Draw the planned outline of the previewed glyph on the preview master; None when there is none."""
        shown = self._shown()
        for row in rows:
            if (
                row.glyph == shown
                and row.master == self.master
                and row.snap is not None
                and row._executable
            ):
                overlay = geometry.ghost(geometry.simulate(row.snap, row.steps))
                if self.preview is not None:
                    self.preview.set_overlay(overlay)
                return overlay
        if self.preview is not None:
            self.preview.set_overlay(None)
        return None

    # Writes ----------------------------------------------------------------
    def apply(self, action: str, planner: Planner, names: Sequence[str] | None = None, *, all_masters: bool = False,
              masters: Sequence[str] | None = None, allow_bases: bool = False, allow_hinted: bool = False,
              selected_components: bool = False, whole_layer: bool = False, preview_attachments: tuple | None = None) -> bool:  # fmt: skip
        """Plan, then write every changed layer as one ``"<App>: <action> <subject>"`` step."""
        app = self.APP
        try:
            rows = self.plan(
                planner,
                names,
                all_masters=all_masters,
                masters=masters,
                allow_hinted=allow_hinted,
                selected_components=selected_components,
                whole_layer=whole_layer,
            )
        except ERRORS as error:
            self.say(f"{app}: {error}")
            return False
        blocked = [row for row in rows if row.blocked]
        if blocked:
            first = next(
                change.problem for change in blocked[0].changes if change.problem
            )
            self.say(
                f"{app}: refused. {blocked[0].glyph} ({blocked[0].master}): {first}"
            )
            self._refresh()
            return False
        pending = [row for row in rows if row._executable]
        if not pending:
            self.say(f"{app}: {no_change(rows)}{_skipped(rows)}")
            self._refresh()
            return False
        if (
            preview_attachments is not None
            and self.attachments() != preview_attachments
        ):
            self.say(
                "Selection or proposed edits changed. Preview again before applying."
            )
            return False
        label = f"{app}: {action} {geometry.subject([row.glyph for row in pending])}"
        try:
            layers = [self.layer(row.glyph, row.master) for row in pending]
            glyphs = list(
                {row.glyph: self.native_glyph(row.glyph) for row in pending}.values()
            )
            expected = [geometry.simulate(row.snap, row.steps) for row in pending]  # type: ignore[arg-type]
        except ERRORS as error:
            self.say(f"{app}: {error}")
            return False

        rounding_errors = []
        bases = []

        def mutate() -> None:
            for index, (row, layer) in enumerate(zip(pending, layers)):
                steps = row.steps
                native.write(layer, steps)
                if any(s[0] == "node" or (s[0] == "shape" and s[3]) for s in steps):
                    stored = geometry._stored_plan(
                        expected[index], native.snapshot(layer), steps
                    )
                    if stored is None:
                        rounding_errors.append(
                            f"{row.glyph} ({row.master}): a node exceeds rounding tolerance"
                        )
                    else:
                        expected[index] = stored
            cache = {}
            bases.extend(links.linked_bases(layer, cache) for layer in layers)

        def read_back() -> list[str]:
            problems = list(rounding_errors)
            for row, layer, want, moving in zip(pending, layers, expected, bases):
                problems += geometry.verify(
                    f"{row.glyph} ({row.master})",
                    want,
                    native.snapshot(layer),
                    row.steps,
                    original=row.snap,
                    bases=moving,
                )
            return problems

        links.tooltip(getattr(self.shell, "status", None), ())
        committed = self.shell.history(
            label,
            glyphs,
            mutate,
            layers=layers,
            read_back=read_back,
            allow_bases=allow_bases,
        )
        if committed is None:
            self._refresh()
            return False
        mismatches = list(getattr(committed, "mismatches", ()) or ())
        if mismatches:
            self.say(
                "Partly applied: "
                + "; ".join(text.removesuffix(".") for text in mismatches)
                + f". Some changes may remain. Use Edit > Undo. {ROUNDING_NOTE}"
            )
        else:
            linked = {
                row.glyph: want.formulas
                for row, want in zip(pending, expected)
                if want.formulas
            }
            done = {
                "transform": "Transformed",
                "rotate": "Rotated the selection on",
                "slant": "Slanted",
                "align": "Aligned the selection on",
                "nudge": "Nudged nodes on",
                "overlap": "Overlapped nodes on",
                "simplify": "Simplified outlines on",
                "reflect horizontal": "Reflected the selection horizontally on",
                "reflect vertical": "Reflected the selection vertically on",
            }.get(action, "Updated")
            text = f"{done} {plural(len(layers), 'layer')} in {plural(len(glyphs), 'glyph')}."
            if note := getattr(committed, "pending_note", ""):
                text += " " + note
            self.say(f"{text}{_skipped(rows)} {links.result(linked)}".strip())
            links.tooltip(getattr(self.shell, "status", None), linked)
        if self.preview is not None:
            self.preview.set_overlay(None)
            self.preview.refresh()
        self._refresh()
        return not mismatches

    def shell_status(self) -> str:
        status = getattr(self.shell, "status", None)
        return str(get(status.text)) if hasattr(status, "text") else self.status

    def _refresh(self) -> None:
        for view in list(self.views):
            view()

    def remove_hints(
        self, names: Sequence[str] | None = None, *, all_masters: bool = False
    ) -> int:
        """Remove PostScript hints from the chosen layers: one ``"<App>: remove hints <glyph>"`` step each."""
        app = self.APP
        removed = 0
        pending = []
        skipped = []
        try:
            chosen, targets = self._names(names), self.targets(all_masters)
            for name in dict.fromkeys(chosen):
                glyph = self.native_glyph(name)
                if automatic := _auto_master(glyph):
                    skipped.append(f"{name} ({automatic}): automatic layer")
                    continue
                for master in targets:
                    layer = self.layer(name, master)
                    if layer is None or not fontui.layer_is_hinted(layer).ps_hints:
                        continue
                    if note := _protected_note(layer):
                        skipped.append(f"{name} ({master}): {note}")
                        continue
                    pending.append((name, master, glyph.id, layer.id))
            for name, master, glyph_id, layer_id in pending:
                # Each separate Undo step can dispatch native callbacks.
                glyph = self.native_glyph(name)
                layer = glyph.findLayer(master)
                if (
                    glyph.id != glyph_id
                    or layer is None
                    or getattr(layer, "isNull", False)
                    or layer.id != layer_id
                    or _protected_note(layer)
                    or not fontui.layer_is_hinted(layer).ps_hints
                ):
                    raise ValueError(f"{name} ({master}) changed. Check the targets again.")
                state = fontui.remove_hints(
                    layer, f"{app}: remove hints {name}", glyph=glyph, commit=self._commit
                )
                if state.ps_hints:
                    raise ValueError(f"{name} ({master}): PostScript hints remain.")
                removed += 1
        except (*ERRORS, TimeoutError) as error:
            message = f"{app}: {error}"
            if removed:
                message += f" Removed PostScript hints from {plural(removed, 'layer')}. Use Edit > Undo once per layer."
                self._refresh()
            self.say(message)
            return removed
        summary = (
            f"Removed PostScript hints from {plural(removed, 'layer')}."
            if removed
            else f"{app}: no PostScript hints removed."
        )
        self.say(summary + (" Skipped: " + "; ".join(skipped) if skipped else ""))
        self._refresh()
        return removed

    def _commit(
        self,
        label: str,
        layers: list[Any],
        glyphs: list[Any],
        mutate: Any,
        read_back: Any,
    ) -> Any:
        result = self.shell.history(
            label, glyphs, mutate, layers=layers, read_back=read_back, operation="marks"
        )
        if result is None or getattr(result, "mismatches", ()):
            raise RuntimeError(self.shell_status())
        return result
