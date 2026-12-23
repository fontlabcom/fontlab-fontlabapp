# this_file: src/fontlabapp/studios/outline_doctor/session.py
# SPDX-License-Identifier: Apache-2.0
"""Outline Doctor session: scan, plan, ghost and fix through the check registry.

What: ``Doctor`` reuses the Transform Studio session for fonts, masters,
glyph lookup and hint removal, and adds ``scan`` (read-only: never opens a
history step), ``plan`` (with the compatibility guard of the Scriptmix
outline panel), ``ghost`` (the planned after-outline over the TGlyph
preview, with the affected points highlighted) and ``fix`` (one
``AppShell.history`` step named ``"Outline Doctor: <action> <subject>"`` on
the explicit layers, then the check's own read-back).
Why: every ``checks.Check`` runs through the same guarded path. Layers with
PostScript hints are refused unless the caller opts in.
"""

from collections.abc import Callable, Mapping, Sequence
from typing import Any, NamedTuple

from fontlabapp.core.sharing import _content_locked
import fontlabapp.core.outline as outline
import fontlabapp.core.sharing as sharing
import fontlabapp.fontui as fontui
from fontlabapp.core import edit_guards
from fontlabapp.core import linked_metrics as links
from fontlabapp.core.scripting import (
    UNKNOWN_NOTE,
    _all_kept,
    _is_kept,
    _kept_components,
    _native_id,
)

from .._records import _shape_content
from ..transform_studio.geometry import (
    Contour,
    Layer,
    Node,
    Overlay,
    OverlayContour,
    OverlayPoint,
    Shape,
    apply,
    subject,
)
from ..transform_studio.model import extent_changed
from ..transform_studio.native import matrix_of, snapshot
from ..transform_studio.session import (
    AUTO_NOTE,
    ERRORS,
    HINT_NOTE,
    MISSING_NOTE,
    ROUNDING_NOTE,
    Studio,
    _auto_master,
    _protected_note,
)
from . import APP
from .model import Check, Context, Issue, held_back, plural

ALL_GLYPHS_NOTE = "whole font"


class Row(NamedTuple):
    """One glyph layer: its live layer (None when skipped), issues and skip note."""

    glyph: str
    master: str
    layer: Any
    issues: tuple[Issue, ...]
    note: str = ""
    snap: Layer | None = None
    scope: tuple = ()

    def review(self) -> tuple:
        """Compare planned results without retaining native edit wrappers as identity."""
        changes = tuple(i._replace(edit=True) for i in self.issues if i.edit is not None)
        return self.glyph, self.master, self.note, self.scope, self.snap, changes

    @property
    def edits(self) -> list[Any]:
        return [issue.edit for issue in self.issues if issue.edit is not None]

    @property
    def problem(self) -> str:
        return next((issue.problem for issue in self.issues if issue.problem and issue.edit is None
                     and issue.problem != "gap"), "")  # fmt: skip


def _skip_kept(
    package: Any, glyph: Any, layer: Any, issues: tuple[Issue, ...]
) -> tuple[Issue, ...] | None:
    """The rule of the Round Coordinates script, marks included; None when unknown."""
    moved = [i.edit[1] for i in issues if i.edit and i.edit[0] == "offset"]
    if not moved:
        return issues
    kept = _kept_components(package, glyph, layer, moved)
    if kept is None:
        return None
    return tuple(
        i._replace(new=kept[i.edit[1].id], edit=None, key=i.edit[1].id)
        if i.edit and i.edit[0] == "offset" and i.edit[1].id in kept
        else i
        for i in issues
    )


def _only_kept(rows: Sequence[Row]) -> str:
    """The status text when components that must stay are the only finding, or ""."""
    kept = [issue.new for row in rows for issue in row.issues if _is_kept(issue.new)]
    return _all_kept(kept) if kept and not any(row.edits for row in rows) else ""


def _skipped(rows: Sequence[Row]) -> str:
    notes = dict.fromkeys(
        f"{r.glyph} ({r.master}): {r.note.removesuffix(', skipped').rstrip('.')}"
        for r in rows
        if r.note
    )
    return " Skipped: " + "; ".join(notes) if notes else ""


def _outline_row(row: Row) -> Row:
    """Destructive edits start with the shape or contour they rewrite."""

    def key(item: Any) -> tuple:
        return type(item), _native_id(item)

    targets = {key(edit[0]) for edit in row.edits}
    facts = []
    for shape in row.layer.shapes:
        if shape.isComponent:
            continue
        matched = targets.intersection(map(key, (shape, *shape.contours)))
        if not matched:
            continue
        if _content_locked(shape):
            return Row(row.glyph, row.master, None, (), "locked shape")
        targets.difference_update(matched)
        facts.append(_shape_content(shape))
    if targets:
        return Row(row.glyph, row.master, None, (), "outline changed, preview again")
    return row._replace(scope=(getattr(row.layer, "id", None), tuple(facts)))


def _freeze(row: Row, scope: tuple) -> Row:
    if row.note or not row.edits:
        return row._replace(scope=scope)
    # Linked metrics can shift even the shapes outside the planned outlines.
    snap = snapshot(row.layer) if not row.scope or links.formulas(row.layer) else None
    return row._replace(scope=scope + row.scope, snap=snap)


class Doctor(Studio):
    """The Outline Doctor session (see the module docstring)."""

    APP = APP

    def __init__(self, shell: Any, *, measures: Callable[[Any], Callable[[str], tuple]] | None = None,
                 **kwargs: Any) -> None:  # fmt: skip
        super().__init__(shell, **kwargs)
        self._measures = measures or _font_measures

    # Reading -------------------------------------------------------------------
    def font_glyphs(self) -> list[str]:
        return [str(glyph.name) for glyph in self.package().fgPackage.glyphs]

    @sharing.sharing_operation()
    def scan(self, check: Check, options: Mapping[str, Any] | None = None, names: Sequence[str] | None = None, *,
             all_masters: bool = False, whole_font: bool = False) -> list[Row]:  # fmt: skip
        """Run ``check`` as a read-only report: no history step, no writes."""
        chosen = self.font_glyphs() if whole_font else self._names(names)
        rows = self._rows(
            check, options, chosen, self.targets(all_masters), allow_hinted=True
        )
        self.rows = rows
        found = sum(len(row.issues) for row in rows)
        where = ALL_GLYPHS_NOTE if whole_font else subject(chosen)
        self.say(
            f"{check.title} found {plural(found, 'item')} in {where}. The font is unchanged."
        )
        return rows

    @sharing.sharing_operation()
    def plan(self, check: Check, options: Mapping[str, Any] | None = None, names: Sequence[str] | None = None, *,
             all_masters: bool = False, compatible: bool = True, allow_hinted: bool = False) -> list[Row]:  # fmt: skip
        """Plan ``check`` (read-only). Structural fixes with ``compatible`` plan every master."""
        if not check.report:
            edit_guards.require_foreground()
        guard = (check.structural and compatible) or check.key == "make_compatible"
        chosen, targets = self._names(names), self.targets(all_masters)
        package = self.package()
        rows = self._rows(
            check,
            options,
            chosen,
            self.targets(True) if guard and not all_masters else targets,
            allow_hinted=allow_hinted,
            guard=guard,
            editing=True,
        )
        if guard and check.structural:
            rows = self._guard(rows, targets)
        scope = (
            getattr(package, "id", None),
            check.key,
            tuple(sorted({**check.defaults(), **(options or {})}.items())),
            all_masters,
            guard,
            allow_hinted,
        )
        self.rows = [
            _freeze(row, scope)
            for row in rows
            if row.master in targets or row.layer is None
        ]
        return self.rows

    def _rows(self, check: Check, options: Mapping[str, Any] | None, names: Sequence[str], masters: Sequence[str],
              *, allow_hinted: bool, guard: bool = False, editing: bool = False) -> list[Row]:  # fmt: skip
        values = {**check.defaults(), **(options or {})}
        destructive = check.structural or check.key in (
            "curve_all_straights",
            "straighten_all_curves",
            "correct_direction",
        )
        measures = self._measures(self.package()) if check.key == "near_miss" else None
        rows = []
        for name in names:
            glyph = self.native_glyph(name)
            # History refuses an owner of any automatic layer, even outside the targets.
            if editing and (auto := _auto_master(glyph)):
                rows.append(Row(name, auto, None, (), AUTO_NOTE))
                continue
            reference = self.layer(name, self.master) if self.master else None
            layers = []
            for master in masters:
                layer = self.layer(name, master)
                if layer is None:
                    note = MISSING_NOTE
                elif editing:
                    note = _protected_note(
                        layer,
                        check_shapes=not destructive
                        and check.key != "round_coordinates",
                    )
                    if destructive and not note:
                        locks = [
                            _content_locked(s) for s in layer.shapes if not s.isComponent
                        ]
                        if locks and all(locks):
                            note = "locked shape"
                else:
                    note = AUTO_NOTE if layer.autoLayer else ""
                if guard and note:
                    layers = [(master, None, note)]
                    break
                layers.append((master, layer, note))
            for master, layer, note in layers:
                if note:
                    rows.append(Row(name, master, None, (), note))
                    continue
                try:
                    issues = tuple(
                        check.plan(
                            layer, values, Context(name, master, reference, measures)
                        )
                    )
                    if check.key == "round_coordinates":
                        issues = _skip_kept(self.package(), glyph, layer, issues)
                        if issues is None:
                            rows.append(Row(name, master, None, (), UNKNOWN_NOTE))
                            continue
                        if editing and (reason := outline._round_lock(issues)):
                            rows.append(Row(name, master, None, (), reason))
                            continue
                except ERRORS as error:
                    rows.append(Row(name, master, layer, (), f"skipped: {error}"))
                    continue
                note = ""
                if any(i.edit is not None for i in issues) and not allow_hinted:
                    hinted = fontui.layer_is_hinted(layer)
                    note = hinted.text() + HINT_NOTE if hinted else ""
                row = Row(name, master, layer, issues, note)
                if editing and destructive and row.edits and not note:
                    row = _outline_row(row)
                rows.append(row)
        return rows

    @staticmethod
    def _guard(rows: list[Row], targets: Sequence[str]) -> list[Row]:
        """Hold back a glyph's edit when its masters would stop matching."""
        result = []
        for name in dict.fromkeys(row.glyph for row in rows):
            mine = [row for row in rows if row.glyph == name]
            reason = held_back(
                {row.master: [] if row.note else list(row.issues) for row in mine},
                targets,
            )
            for row in mine:
                if reason:
                    row = row._replace(issues=tuple(i._replace(new=reason, edit=None, after=())
                                                    if i.edit is not None else i for i in row.issues))  # fmt: skip
                result.append(row)
        return result

    # Preview -------------------------------------------------------------------
    def ghost(
        self, rows: Sequence[Row], glyph: str | None = None, master: str | None = None
    ) -> Overlay | None:
        """Draw the planned after-outline of one row over the preview and highlight its points."""
        wanted = [r for r in rows if r.layer is not None and (glyph is None or r.glyph == glyph)
                  and r.master == (master or self.master)]  # fmt: skip
        row = next(
            (r for r in wanted if any(i.after or i.marks for i in r.issues)), None
        )
        if row is None or self.preview is None:
            return None
        changes = dict(entry for issue in row.issues for entry in issue.after)
        overlay = after_overlay(row.layer, changes) if changes else None
        self.preview.set_overlay(overlay)
        marks = tuple(mark for issue in row.issues for mark in issue.marks)
        if marks and hasattr(self.preview, "highlight"):
            self.preview.highlight(points=marks)
        return overlay

    # Writing -------------------------------------------------------------------
    def fix(self, check: Check, options: Mapping[str, Any] | None = None, names: Sequence[str] | None = None, *,
            all_masters: bool = False, compatible: bool = True, allow_hinted: bool = False,
            allow_bases: bool = False, reviewed: Sequence[Row] | None = None) -> bool:  # fmt: skip
        """Apply ``check`` to the planned layers as one Undo step; False when refused.

        ``allow_bases`` (only for checks whose original offered it) lets the
        AppShell edit bases of automatic composites; otherwise it refuses them.
        """
        app = self.APP
        if check.report:
            self.say(f"{app}: {check.title} only reports; nothing to apply.")
            return False
        try:
            rows = self.plan(check, options, names, all_masters=all_masters, compatible=compatible,
                             allow_hinted=allow_hinted)  # fmt: skip
        except ERRORS as error:
            self.say(f"{app}: {error}")
            return False
        if check.key == "round_coordinates" and (kept := _only_kept(rows)):
            self.say(kept)
            return False
        pending = [row for row in rows if row.edits and not row.note]
        if reviewed is not None and [r.review() for r in pending] != [
            r.review() for r in reviewed if r.edits and not r.note
        ]:
            self.say("The targets or proposed fixes changed. Preview again.")
            return False
        blocked = next((row for row in rows if row.problem), None)
        if blocked is not None:
            self.say(
                f"{app}: refused. {blocked.glyph} ({blocked.master}): {blocked.problem}"
            )
            return False
        skipped = _skipped(rows)
        if not pending:
            self.say(f"{app}: no change." + skipped)
            return False
        values = {**check.defaults(), **(options or {})}
        write, verify = check.write, check.verify
        assert write is not None and verify is not None  # fixes always register both
        label = f"{app}: {check.action} {subject([row.glyph for row in pending])}"
        layers = [row.layer for row in pending]
        glyphs = list(
            {row.glyph: self.native_glyph(row.glyph) for row in pending}.values()
        )

        expected = []
        problems = []
        linked = {}

        @sharing.sharing_operation()  # one component-user count per apply pass
        def mutate() -> None:
            for row in pending:
                originals = links._nonzero_anchors(row.layer)
                write(row.layer, row.edits, values)
                before = links.capture(row.layer)
                expected.append((before, originals))
                if before is not None:
                    # Check the fix itself before FontLab reapplies the layer's links.
                    problems.extend(verify(row.layer, row.edits))
                    linked[row.glyph] = before.formulas

        def read_back() -> list[str]:
            found = problems.copy()
            for row, (before, originals) in zip(pending, expected, strict=True):
                if before is None:
                    found.extend(verify(row.layer, row.edits))
                    continue
                try:
                    links.shift(
                        before,
                        row.layer,
                        tolerance=check.readback_tolerance,
                        original_anchors=originals,
                    )
                except ValueError as error:
                    found.append(f"{row.glyph} ({row.master}): {error}")
            return found

        try:
            committed = self.shell.history(label, glyphs, mutate, layers=layers, read_back=read_back,
                                           allow_bases=bool(allow_bases and check.bases))  # fmt: skip
        except ERRORS as error:
            self.say(f"{app}: {error} Some changes may remain. Use Edit > Undo.")
            return False
        if committed is None:
            return False
        mismatches = tuple(getattr(committed, "mismatches", ()) or ())
        if mismatches:
            self.say("Partly applied: " + "; ".join(mismatches)
                     + f". Some changes may remain. Use Edit > Undo. {ROUNDING_NOTE}")  # fmt: skip
        else:
            advice = list(dict.fromkeys(
                text for row in pending if check.advise for text in check.advise(row.layer, row.edits)))  # fmt: skip
            verb, _, what = check.action.partition(" ")
            past = {
                "fix": "Fixed", "retract": "Retracted", "add": "Added",
                "delete": "Deleted", "round": "Rounded", "straighten": "Straightened",
                "curve": "Curved", "remove": "Removed",
            }.get(verb, "Updated")
            text = f"{past} {what} on {plural(len(layers), 'layer')} in {plural(len(glyphs), 'glyph')}."
            if note := getattr(committed, "pending_note", ""):
                text += " " + note
            self.say(text + skipped
                     + (" · " + "; ".join(advice) if advice else "")
                     + (" " + links.result(linked) if linked else ""))  # fmt: skip
            links.tooltip(getattr(self.shell, "status", None), linked)
        if self.preview is not None:
            self.preview.set_overlay(None)
            self.preview.refresh()
        self._refresh()
        return not mismatches


def linked_preview(rows: Sequence[Row]) -> str:
    """Compare the planned ghost and component offsets with the current ink bounds."""
    names = []
    for row in rows:
        before = row.snap
        if row.note or before is None or not before.formulas:
            continue
        changes = dict(entry for issue in row.issues for entry in issue.after)
        overlay = after_overlay(row.layer, changes)
        contours = tuple(
            Contour(tuple(Node(p.x, p.y, p.on_curve) for p in c.points), c.closed)
            for c in overlay.contours
        )
        # FontLab raises when a native object is compared with text.
        offsets = {
            edit[1].id: edit[2] for edit in row.edits
            if isinstance(edit[0], str) and edit[0] == "offset"
        }  # fmt: skip
        shapes = [Shape(contours=contours)]
        for shape in before.shapes:
            if shape.component:
                offset = offsets.get(shape.component_id, shape.matrix[4:])
                shapes.append(shape._replace(matrix=(*shape.matrix[:4], *offset)))
        if extent_changed(before, before._replace(shapes=tuple(shapes))):
            names.append(row.glyph)
    return links.preview(names)


def after_overlay(layer: Any, changes: Mapping[tuple[int, int], Any]) -> Overlay:
    """The layer's own outline in glyph space with planned contours replaced or removed."""
    drawn = []
    for position, shape in enumerate(layer.shapes):
        if shape.isComponent:
            continue
        matrix = matrix_of(shape.transform)
        for index, contour in enumerate(shape.contours):
            if (position, index) in changes:
                points = changes[(position, index)]
                if points is None:
                    continue
            else:
                points = [
                    (*apply(matrix, float(n.x), float(n.y)), bool(n.isOn()))
                    for n in contour.nodes()
                ]
            drawn.append(OverlayContour(tuple(OverlayPoint(x, y, "line" if on else None, False)
                                              for x, y, on in points), bool(contour.closed)))  # fmt: skip
    return Overlay(tuple(drawn))


def _font_measures(package: Any) -> Callable[[str], tuple]:
    """Per-master (metrics, horizontal stems, vertical stems) read once from fontpr."""
    data = outline.font_info(package)
    return lambda master: outline.master_measures(data, master)
