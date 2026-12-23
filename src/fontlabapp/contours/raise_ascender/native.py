# this_file: src/fontlabapp/contours/raise_ascender/native.py
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Complete original target policies with explicit unsupported native boundaries.

Whole selection and first-parent ALL foreground layers remain the denominator.
Unknown associations, implicit editor slots, generated/hinted/automatic writers
are not silently omitted or claimed equivalent through refusal. Native history,
full metadata and save/reopen qualification remain required.
"""

from dataclasses import dataclass, field, replace
from threading import current_thread, main_thread
from time import monotonic
from typing import Any

from fontlabapp import _native
from fontlabapp.core import linked_metrics as links
import fontlabapp.core.edit_guards as edit_guards
import fontlabapp.core.history.glyphs as history  # noqa: PLR0402 - the package __getattr__ is native
from fontlabapp.contours.raise_ascender._capture import (
    closure,
    dependencies,
    masters,
    selected,
)
from fontlabapp.contours.raise_ascender._geometry import prepare, read
from fontlabapp.contours.raise_ascender._write import run
from fontlabapp.contours.raise_ascender.model import (
    Layer,
    associated_master,
    check,
    number,
    plan,
)
from fontlabapp.contours.writer import _locked
from fontlabapp.core.scripting import _selection_action, current_package


@dataclass(frozen=True)
class Bound:
    """Compare captured facts while retaining exact native owners for attachment."""

    key: str
    name: str
    facts: tuple
    source: Layer
    glyph: Any = field(compare=False, repr=False)
    layer: Any = field(compare=False, repr=False)
    linked: Any = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class Snapshot:
    """Entire target occurrence, named metrics and whole-font dependency fence."""

    context: tuple
    masters: tuple
    dependencies: tuple
    rows: tuple[Bound, ...]
    carriers: tuple = field(compare=False, repr=False)
    skipped: str = ""


class Backend:
    """Capture selection fresh per click while staying bound to the original font."""

    def __init__(self) -> None:
        package = current_package()
        self.identity = None if package is None else int(package.id)

    def capture(self, all_layers: bool, deadline: float) -> Snapshot:
        """Read full target order, geometry and source-master metrics twice."""
        if current_thread() is not main_thread():
            raise RuntimeError("Run Raise Ascender on the main UI thread.")
        first = self._read(all_layers, deadline)
        second = self._read(all_layers, deadline)
        check(deadline)
        if first != second:
            raise ValueError(
                "Font, selection, metrics or geometry changed during capture."
            )
        return second

    def _read(self, all_layers: bool, deadline: float) -> Snapshot:
        check(deadline)
        document, targets = selected(all_layers, deadline)
        package = document.package
        if int(package.id) != self.identity:
            raise ValueError(
                "The original font is no longer current; reopen Raise Ascender."
            )
        metrics = masters(package, deadline)
        deps = dependencies(package, deadline)
        # History cannot enrol a glyph that owns any automatic layer.
        automatic = {
            owner: name
            for owner, _, layers in deps
            for _, name, auto, _ in layers
            if auto
        }
        mapping, rows, skipped = dict(metrics), [], []
        protected = []
        for index, (glyph, layer) in enumerate(targets):
            check(deadline)
            if (
                int(layer.glyph.id) != int(glyph.id)
                or layer.isNull
                or not layer.isValid
            ):
                raise ValueError("Target layer owner or identity changed.")
            auto_master = automatic.get(int(glyph.id))
            if layer.autoLayer or auto_master is not None or _locked(layer):
                protected.append(
                    (index, int(glyph.id), int(layer.id), bool(layer.autoLayer))
                )
                reason = layer.name if layer.autoLayer else auto_master or layer.name
                skipped.append(f"{glyph.name}/{reason}")
                continue
            points, state, _ = read(layer, deadline)
            master = associated_master(str(layer.name), mapping)
            key = f"{int(glyph.id)}:{int(layer.id)}"
            facts = (
                int(glyph.id),
                int(layer.id),
                str(glyph.name),
                bool(layer.autoLayer),
                state,
            )
            rows.append(
                Bound(
                    key,
                    str(glyph.name),
                    facts,
                    Layer(key, None if master is None else mapping[master], points),
                    glyph,
                    layer,
                )
            )
        check(deadline)
        note = ""
        if skipped:
            note = (
                "Locked or automatic layers skipped: "
                + ", ".join(dict.fromkeys(skipped))
                + "."
            )
        context = (*document.context, tuple(protected))
        return Snapshot(context, metrics, deps, tuple(rows), document.carriers, note)

    @_selection_action()
    def execute(
        self, amount: str, all_layers: bool, *, disclosure: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Stage the action and validate each sequential result.

        Return queue IDs and their date caveat with the counters. An optional
        disclosure mapping receives the caveat before history, including on
        failure; without a mapping, the caveat is printed for script callers.
        """
        pending = {"pending_updates": (), "pending_note": ""}
        edit_guards.disclose(pending, disclosure)
        deadline = monotonic() + 5
        before = self.capture(all_layers, deadline)
        steps = plan(tuple(row.source for row in before.rows), amount, deadline)
        skipped = {"skipped": before.skipped} if before.skipped else {}
        if skipped and not steps and number(amount):
            raise ValueError("Nothing to change. " + before.skipped)
        touched = {
            row.name
            for row, step in zip(before.rows, steps, strict=True)
            if step.changed
        }
        affected = closure(before.dependencies, touched, deadline)
        for _, name, layers in before.dependencies:
            check(deadline)
            for _, _, auto, _ in layers:
                check(deadline)
                if auto and name in affected:
                    raise ValueError(
                        "Automatic dependants cannot yet preserve full native history; no partial action."
                    )
        if not touched:
            return {
                "occurrences": len(steps),
                "undo_steps": 0,
                "nodes": 0,
                **pending,
                **skipped,
            }
        native, qt = _native("fontlab"), _native("PythonQt")
        shapes, expected, work = {}, before, []
        linked = {}
        for index, step in enumerate(steps):
            check(deadline)
            row = expected.rows[index]
            # Repeated occurrences start at the stored, possibly rounded positions.
            if row.key in shapes and step.before != row.source.points:
                step = plan((row.source,), amount, deadline)[0]
            originals = (
                shapes[row.key] if row.key in shapes else tuple(row.layer.shapes)
            )
            jobs, future = prepare(row.layer, step, originals, qt, deadline)
            shapes[row.key] = future
            if not jobs:
                work.append((row.glyph, row.layer, (), (), expected, 0))
                continue
            target = links.capture(row.layer, shapes=future)
            if target is not None:
                linked[row.name] = links.formulas(row.layer)
                # Repeated occurrences share the pin history across separate Undo steps.
                originals = row.linked[1] if row.linked else links._nonzero_anchors(row.layer)
                target = (target, originals)
            points, state, _ = read(
                row.layer, deadline, future, metadata_only=target is not None
            )
            facts = (*row.facts[:4], state)
            updated = tuple(
                replace(
                    other,
                    facts=facts,
                    source=replace(other.source, points=points),
                    linked=target,
                )
                if other.key == row.key
                else other
                for other in expected.rows
            )
            expected = replace(expected, rows=updated)
            dependants = self._dependants(row, before.dependencies, deadline)
            changed = sum(a != b for a, b in zip(step.before, points, strict=True))
            work.append((row.glyph, row.layer, jobs, dependants, expected, changed))
        edited = [row for row in work if row[2]]
        facts = history.auto_facts(
            (name, auto, bases)
            for _, name, layers in before.dependencies
            for _, _, auto, bases in layers
        )
        left_out = history._left_out([row[1] for row in edited], [row[0] for row in edited], facts)
        if self.capture(all_layers, deadline) != before:
            raise ValueError("Source changed before history.")
        ids = edit_guards.pending_updates(native)
        pending = {
            "pending_updates": ids,
            "pending_note": edit_guards.pending_note(ids),
        }
        edit_guards.disclose(pending, disclosure)
        check(deadline)
        result = run(
            tuple(work),
            lambda expected: self.validate(expected, all_layers, deadline),
            native,
            qt,
            deadline,
        )
        undo_note = history._undo_note(left_out)
        return {
            **result,
            **pending,
            **skipped,
            **({"linked": linked} if linked else {}),
            **({"undo_note": undo_note} if undo_note else {}),
        }

    def validate(self, expected: Snapshot, all_layers: bool, deadline: float) -> None:
        """Refuse callback-driven geometry/selection/metric changes before later scopes."""
        actual = self.capture(all_layers, deadline)
        rows = []
        for want, got in zip(expected.rows, actual.rows, strict=True):
            if want.linked is not None:
                target, originals = want.linked
                links.shift(
                    target, got.layer, tolerance=0.0, original_anchors=originals
                )
                originals.update(links._nonzero_anchors(got.layer))
                _, state, _ = read(got.layer, deadline, metadata_only=True)
                got = replace(
                    got,
                    facts=(*got.facts[:4], state),
                    source=replace(got.source, points=want.source.points),
                )
            rows.append(got)
        if replace(actual, rows=tuple(rows)) != expected:
            raise ValueError(
                "Native result or source changed; stop before later occurrences."
            )

    def _dependants(self, row: Bound, dependencies: tuple, deadline: float) -> tuple:
        """Enroll transitive normal component owners without notifying automatic layers."""
        affected, owners = closure(dependencies, {row.name}, deadline), []
        for identity, name, _ in dependencies:
            check(deadline)
            if name in affected and name != row.name:
                glyph = row.glyph.package.findName(name)
                if glyph is None or int(glyph.id) != identity:
                    raise ValueError("A component dependant identity changed.")
                owners.append(glyph)
        return tuple(owners)
