# this_file: src/fontlabapp/guides/rewrite/studio.py
# SPDX-License-Identifier: Apache-2.0
"""Guide job lists for the existing writers. Rebuild jobs before writing."""

from collections import Counter
from dataclasses import dataclass, field, replace
from math import degrees
from time import monotonic
from typing import Any

from fontlabapp.core import edit_guards
import fontlabapp.guides.inspect.model as guides
from fontlabapp.guides.inspect.sources import shape_source
import fontlabapp.guides.rewrite.model as rewrite
from fontlabapp.masters.background.mask import is_view
from fontlabapp.masters.layers.writer import plural

COPY = "Copy Guides Between Masters"
EDIT = "Guide List Editor"
GRID = "Grid Generator"
NAMED = "Font Guides Panel"
METRIC = "Metric Reference Lines"
CLEAR = "Clear Glyph Guides"
PERP = "Perpendicular Guides"


@dataclass
class Plan:
    facts: tuple
    rows: list = field(default_factory=list)
    jobs: list = field(default_factory=list)
    message: str = ""
    blocked: str = ""
    default_master: str = ""
    empty: str = ""
    grid_content: tuple | None = None
    grid_source: tuple | None = None
    font_names: tuple = ()
    snapshot: "_Snapshot | None" = None


def _identity(glyph: Any, layer: Any, native: list) -> tuple:
    raw = tuple(
        (g.centerPoint.x(), g.centerPoint.y(), g.angle, str(g.name)) for g in native
    )
    return int(glyph.id), int(layer.id), raw


def _copy(
    plan: Plan, glyph: Any, targets: list, source: str, replace: bool, scale: bool
) -> list:
    origin = glyph.findLayer(source)
    if origin is None or origin.isNull:
        return []
    facts = []
    source_guides = guides.glyph_guides(origin)
    if source_guides:
        plan.empty = ""
    for master, layer in targets:
        label = f"{glyph.name} · {master}"
        if master == source:
            continue
        if layer.autoLayer or layer.isLocked:
            reason = "Automatic" if layer.autoLayer else "Locked"
            plan.rows.append((label, f"{reason} layer, skipped"))
            continue
        new = rewrite.target_records(origin, layer, replace, scale)
        if new is None:
            plan.rows.append((label, "Nonpositive width, skipped"))
            continue
        native = guides.glyph_guides(layer)
        old = [guides.guide_record(g) for g in native]
        if old == new:
            continue
        if not facts:
            facts.append(_identity(glyph, origin, source_guides))
        widths = (origin.advanceWidth, layer.advanceWidth) if scale else ()
        facts.append((master, _identity(glyph, layer, native), widths))
        plan.jobs.append((glyph, layer, new))
        before, after = Counter(old), Counter(new)
        if before == after:
            plan.rows.append((label, "Reorder"))
        for action, changes in (("Remove", before - after), ("Add", after - before)):
            plan.rows.extend((label, action, *record) for record in changes.elements())
    return facts


def _edit(plan: Plan, glyph: Any, targets: list, cells: tuple | None) -> list:
    wanted = {
        master: []
        for master, layer in targets
        if not layer.autoLayer and not layer.isLocked
    }
    plan.default_master = (
        plan.facts[1] if plan.facts[1] in wanted else next(iter(wanted), "")
    )
    skipped = [master for master, _ in targets if master not in wanted]
    plan.message = f"Glyph {glyph.name}."
    if skipped:
        plan.message += " Locked or automatic layers skipped — " + ", ".join(skipped)
    for index, row in enumerate(cells or ()):
        master, record = rewrite.parse_row(row, index)
        if master in skipped:
            raise ValueError(f"{master} is locked or automatic. Revert and try again.")
        if master not in wanted:
            raise ValueError(
                f"Unknown master on row {index + 1}. Revert and try again."
            )
        wanted[master].append(record)
    facts = []
    for master, layer in targets:
        if master in wanted:
            native = guides.glyph_guides(layer)
            facts.append((master, _identity(glyph, layer, native)))
            old = [guides.guide_record(g) for g in native]
            plan.rows.extend((master, *record) for record in old)
            if cells is not None and old != wanted[master]:
                plan.jobs.append((glyph, layer, wanted[master]))
    return facts


@dataclass(frozen=True)
class _Snapshot:
    """Plain target data for Create and Clear. Only explicit previews and writes scan the font."""

    origin: tuple
    names: tuple
    targets: tuple
    dependencies: tuple
    levels: dict
    grid_source: tuple | None = None
    drawing: tuple | None = None
    font_names: tuple | None = None


def _capture(package: Any, action: str, live: dict) -> _Snapshot:
    glyphs = guides.selected_glyphs(package)
    names = tuple(g.name for g in glyphs)
    masters = tuple(package.masters)
    current = package.master
    targets = []
    for glyph in glyphs:
        for master, layer in guides.master_layers(glyph, masters):
            if is_view(layer):
                raise ValueError("Choose a foreground layer to edit glyph guides.")
            native = guides.glyph_guides(layer)
            live[glyph.name, master] = glyph, layer, native
            records = tuple(guides.guide_record(g) for g in native)
            identity = _identity(glyph, layer, native)
            targets.append(
                (glyph.name, master, identity, layer.autoLayer, layer.isLocked, records)
            )
    levels = {}
    if action != CLEAR:
        levels = {m: guides.metric_values(package, m) for m in masters}
    return _Snapshot(
        (package.id, current, masters),
        names,
        tuple(targets),
        guides.dependency_values(package),
        levels,
    )


def _with_grid(package: Any, source: _Snapshot) -> _Snapshot:
    first = source.names[:1]
    current = package.master
    levels = source.levels[current]
    grid_source = (
        package.id,
        current,
        first,
        levels,
        shape_source(package, first, [current], geometry=True),
    )
    layer = package.findName(first[0]).findLayer(current) if first else None
    drawing = (None, 0, (-250, 750))
    if layer is not None and not layer.isNull:
        frame = (levels["Descender"], levels["Ascender"])
        drawing = (guides.layer_path(layer), layer.advanceWidth, frame)
    return replace(source, grid_source=grid_source, drawing=drawing)


def _records(
    plan: Plan, source: _Snapshot, action: str, masters: tuple, options: tuple
) -> dict:
    if action == GRID:
        records = guides.grid(*options)
        path, width, frame = source.drawing
        plan.grid_source = source.grid_source
        plan.grid_content = (path, width, records, frame)
        return dict.fromkeys(masters, records)
    if action == NAMED:
        plan.font_names = source.font_names
        vertical, pos, name = options
        record = (pos, 0, 90, name) if vertical else (0, pos, 0, name)
        if not name:
            plan.empty = "Enter a guide name."
        return dict.fromkeys(masters, [record] if name else [])
    labels, offset = options
    if not labels:
        plan.empty = "Choose at least one metric."
    return {
        master: [
            (0, round(value + offset, 2), 0, label)
            for label, value in source.levels[master].items()
            if label in labels
        ]
        for master in masters
    }


def _preview(source: _Snapshot, action: str, masters: tuple, options: tuple) -> Plan:
    targets = tuple(t for t in source.targets if t[1] in masters)
    plan = Plan(
        (source.origin, source.names, targets, action, masters, options),
        snapshot=source,
    )
    if not source.names:
        plan.message = "Select glyphs in the Font window, then refresh."
    wanted = {} if action == CLEAR else _records(plan, source, action, masters, options)
    for name, master, _, auto, locked, records in targets:
        label = f"{name} · {master}"
        if action == CLEAR:
            remove = [r for r in records if rewrite.matches(r, *options)]
            if not remove:
                continue
            if auto or locked:
                reason = "Automatic" if auto else "Locked"
                plan.rows.append((label, f"{reason} layer, skipped"))
                continue
            plan.rows.extend((label, rewrite.direction_of(r), *r) for r in remove)
            plan.jobs.append((name, master, remove))
        elif auto or locked:
            reason = "Automatic" if auto else "Locked"
            plan.rows.append((label, "", f"{reason} layer, skipped"))
        else:
            existing = set(records)
            add = [r for r in wanted[master] if r not in existing]
            for record in wanted[master]:
                x, y, angle, title = record
                plan.rows.append(
                    (label, title, "Keep" if record in existing else "Add", x, y, angle)
                )
            if add:
                plan.jobs.append((name, master, add))
    # Recompute safety against all dependencies, compare only the reviewed work.
    plan.facts += (plan.grid_source, plan.jobs)
    _block_unsafe(plan, source.dependencies, {name for name, _, _ in plan.jobs})
    return plan


def _block_unsafe(plan: Plan, dependencies: tuple, names: set) -> None:
    blocked = guides.affected_auto_layers(dependencies, names)
    if blocked:
        plan.blocked = (
            "Cannot safely undo changes to automatic dependants — " + ", ".join(blocked)
        )


def _write(package: Any, action: str, plan: Plan, live: dict) -> None:
    jobs = []
    expected = {}
    for name, master, records in plan.jobs:
        glyph, layer, old = live[name, master]
        if action == CLEAR:
            removed = set(records)
            records = [g for g in old if guides.guide_record(g) not in removed]
            expected[name, master] = Counter(map(guides.guide_record, records))
        else:
            expected[name, master] = Counter(map(guides.guide_record, old)) + Counter(
                records
            )
        jobs.append((glyph, layer, records))
    if action == CLEAR:
        result = rewrite.clear(package, jobs, action)
        _verify(package, expected)
        plan.message = f"Removed {plural(result['removed'], 'guide')}."
        return
    note = edit_guards.pending_note(edit_guards.pending_updates())
    result = guides.add_guides(package, jobs, action)
    _verify(package, expected)
    plan.message = f"Added {plural(result['guides'], 'guide')} on {plural(result['layers'], 'layer')}. {note}".strip()


def _verify(package: Any, expected: dict) -> None:
    missed = []
    for (name, master), wanted in expected.items():
        try:
            layer = package.findName(name).findLayer(master)
            records = map(guides.guide_record, guides.glyph_guides(layer))
            actual = Counter(records) if isinstance(wanted, Counter) else tuple(records)
        except (AttributeError, RuntimeError, TypeError, ValueError):
            actual = None
        if actual != wanted:
            missed.append(f"{name} · {master}")
    if missed:
        raise ValueError(
            "Guides did not match the preview on "
            + ", ".join(missed)
            + ". Some changes may remain. Use Edit > Undo and preview again."
        )


def _perpendicular(package: Any, expected: tuple | None) -> Plan:
    from fontlabapp.guides.perpendicular import native

    native.require_main_thread()
    deadline = monotonic() + 2
    source = native.capture(deadline)
    target = source.occurrence
    if source != native.capture(deadline) or target.package.id != package.id:
        raise ValueError("Selection or geometry changed. Preview again.")
    if is_view(target.layer):
        raise ValueError(
            "Select a foreground layer. Embedded backgrounds have no guides of their own."
        )
    if target.layer.isLocked:
        raise ValueError(f"{target.glyph.name} · {target.layer.name} is locked.")
    # Snapshot equality compares plain facts while keeping the selected panel identity alive.
    facts = (source,)
    rows, messages = native.plan(source.nodes, source.components)
    label = f"{target.glyph.name} · {target.layer.name}"
    if not rows:
        raise ValueError("Open a glyph and select at least two nodes or a component.")
    plan = Plan(facts, [(label, "", "Add", x, y, degrees(a)) for x, y, a in rows])
    plan.message = " ".join(messages)
    plan.jobs.append((target.glyph, target.layer, rows))
    if target.layer.autoLayer or guides.affected_auto_layers(
        source.dependencies, {target.glyph.name}
    ):
        plan.blocked = (
            "Cannot safely undo changes to automatic layers or their dependants."
        )
    if expected is not None:
        _check(plan, expected)
        result = native.write(source, rows, deadline)
        plan.message = f"Added {plural(result['guides'], 'guide')}. {plan.message} {result['pending_note']}".strip()
    return plan


def _check(plan: Plan, expected: tuple) -> None:
    if plan.blocked:
        raise ValueError(plan.blocked)
    if not plan.jobs or plan.facts != expected:
        raise ValueError("The selection, font or settings changed. Preview again.")


def run(
    package: Any,
    action: str,
    masters: tuple,
    options: tuple,
    expected: tuple | None = None,
    snapshot: _Snapshot | None = None,
) -> Plan:
    """Preview or rebuild and write only the accepted preview with its original Undo label."""
    if package is None:
        raise ValueError("Open a font first.")
    if action == PERP:
        return _perpendicular(package, expected)
    if action in (GRID, METRIC, NAMED, CLEAR):
        live = {}
        if snapshot is None or expected is not None:
            snapshot = _capture(package, action, live)
        if snapshot.origin != (package.id, package.master, tuple(package.masters)):
            raise ValueError("The font changed. Refresh the preview.")
        if action == GRID and snapshot.drawing is None:
            snapshot = _with_grid(package, snapshot)
        if action == NAMED and snapshot.font_names is None:
            snapshot = replace(
                snapshot, font_names=tuple(guides.font_guide_names(package))
            )
        plan = _preview(snapshot, action, masters, options)
        if expected is not None:
            _check(plan, expected)
            _write(package, action, plan, live)
        return plan
    glyphs = guides.selected_glyphs(package)
    if not glyphs:
        raise ValueError("Select glyphs in the Font window, then refresh.")
    if action == EDIT:
        glyphs = glyphs[:1]
    names = tuple(glyph.name for glyph in glyphs)
    plan = Plan((package.id, package.master, names, action, masters))
    planner = {COPY: _copy, EDIT: _edit}[action]
    facts = []
    inputs = options
    if action == COPY:
        plan.empty = "This master has no guides."
    elif expected is not None:
        # An untouched table row must never turn into a write after Preview.
        unchanged = set(expected[-1][1])
        facts.extend(row for row in expected[-2] if row[0] in unchanged)
        masters = tuple(m for m in masters if m not in unchanged)
        inputs = (tuple(row for row in options[0] if row[0] not in unchanged),)
    for glyph in glyphs:
        targets = guides.master_layers(glyph, masters)
        if any(is_view(layer) for _, layer in targets):
            raise ValueError("Choose a foreground layer to edit glyph guides.")
        facts.extend(planner(plan, glyph, targets, *inputs))
    if action == EDIT:
        facts.sort()
        changed = {layer.name for _, layer, _ in plan.jobs}
        options = (options, tuple(master for master, _ in facts if master not in changed))
    plan.facts += (tuple(facts), options)
    _block_unsafe(
        plan, guides.dependency_values(package), {g.name for g, _, _ in plan.jobs}
    )
    if expected is not None:
        _check(plan, expected)
        wanted = {
            (g.name, layer.name): tuple(records) for g, layer, records in plan.jobs
        }
        result = rewrite.replace_guides(package, plan.jobs, action)
        _verify(package, wanted)
        plan.message = f"Updated guides on {plural(result['layers'], 'layer')}."
    return plan
