# this_file: src/fontlabapp/guides/rewrite/studio.py
# SPDX-License-Identifier: Apache-2.0
"""Guide job lists for the existing writers. Rebuild jobs before writing."""

from collections import Counter
from dataclasses import dataclass, field
from math import degrees
from time import monotonic
from typing import Any

import fontlabapp.guides.inspect.model as guides
import fontlabapp.guides.rewrite.model as rewrite
from fontlabapp.masters.background.mask import is_view

COPY = "Copy Guides Between Masters"
EDIT = "Guide List Editor"
GRID = "Grid Generator"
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


def _copy(
    plan: Plan, glyph: Any, targets: list, source: str, replace: bool, scale: bool
) -> None:
    origin = glyph.findLayer(source)
    if origin is None or origin.isNull:
        return
    for master, layer in targets:
        label = f"{glyph.name} · {master}"
        if master == source:
            continue
        if layer.autoLayer:
            plan.rows.append((label, "Automatic layer, skipped"))
            continue
        new = rewrite.target_records(origin, layer, replace, scale)
        if new is None:
            plan.rows.append((label, "Nonpositive width, skipped"))
            continue
        old = [guides.guide_record(g) for g in guides.glyph_guides(layer)]
        if old == new:
            continue
        plan.jobs.append((glyph, layer, new))
        before, after = Counter(old), Counter(new)
        if before == after:
            plan.rows.append((label, "Reorder"))
        for action, changes in (("Remove", before - after), ("Add", after - before)):
            plan.rows.extend((label, action, *record) for record in changes.elements())


def _edit(plan: Plan, glyph: Any, targets: list, cells: tuple | None) -> None:
    wanted = {master: [] for master, layer in targets if not layer.autoLayer}
    plan.default_master = (
        plan.facts[1] if plan.facts[1] in wanted else next(iter(wanted), "")
    )
    skipped = [master for master, layer in targets if layer.autoLayer]
    plan.message = f"Glyph {glyph.name}."
    if skipped:
        plan.message += " Automatic layers skipped — " + ", ".join(skipped)
    for index, row in enumerate(cells or ()):
        master, record = rewrite.parse_row(row, index)
        if master not in wanted:
            raise ValueError(
                f"Unknown master on row {index + 1}. Revert and try again."
            )
        wanted[master].append(record)
    for master, layer in targets:
        if master in wanted:
            old = [guides.guide_record(g) for g in guides.glyph_guides(layer)]
            plan.rows.extend((master, *record) for record in old)
            if cells is not None and old != wanted[master]:
                plan.jobs.append((glyph, layer, wanted[master]))


def _clear(plan: Plan, glyph: Any, targets: list, direction: str, text: str) -> None:
    for master, layer in targets:
        keep, remove = [], []
        for guide in guides.glyph_guides(layer):
            record = guides.guide_record(guide)
            if rewrite.matches(record, direction, text):
                remove.append(record)
            else:
                keep.append(guide)
        label = f"{glyph.name} · {master}"
        if remove and layer.autoLayer:
            plan.rows.append((label, "Automatic layer, skipped"))
        elif remove:
            plan.jobs.append((glyph, layer, keep))
            plan.rows.extend((label, rewrite.direction_of(r), *r) for r in remove)


def _grid(plan: Plan, glyph: Any, targets: list, wanted: list) -> None:
    for master, layer in targets:
        label = f"{glyph.name} · {master}"
        if layer.autoLayer:
            plan.rows.append((label, "Automatic layer, skipped"))
            continue
        existing = {guides.guide_record(g) for g in guides.glyph_guides(layer)}
        add = [r for r in wanted if r not in existing]
        plan.rows.append((label, f"Add {len(add)}, keep {len(wanted) - len(add)}"))
        if add:
            plan.jobs.append((glyph, layer, add))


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
    # Snapshot equality compares plain facts while keeping the selected panel identity alive.
    facts = (source,)
    rows, messages = native.plan(source.nodes, source.components)
    label = f"{target.glyph.name} · {target.layer.name}"
    plan = Plan(facts, [(label, "Add", x, y, degrees(a)) for x, y, a in rows])
    plan.message = " ".join(messages)
    if rows:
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
        plan.message = f"Added {result['guides']} guides. {plan.message} {result['pending_note']}".strip()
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
) -> Plan:
    """Preview or rebuild and write only the accepted preview with its original Undo label."""
    if package is None:
        raise ValueError("Open a font first.")
    if action == PERP:
        return _perpendicular(package, expected)
    glyphs = guides.selected_glyphs(package)
    if not glyphs:
        raise ValueError("Select glyphs in the Font window, then refresh.")
    names = [glyph.name for glyph in glyphs]
    all_masters = list(package.masters)
    source = guides.source_values(package, names, all_masters, geometry=action == GRID)
    widths = (
        tuple(
            layer.advanceWidth
            for g in glyphs
            for _, layer in guides.master_layers(g, all_masters)
        )
        if action == COPY
        else ()
    )
    plan = Plan(
        (
            package.id,
            package.master,
            tuple(all_masters),
            names,
            source,
            widths,
            action,
            masters,
            options,
        )
    )
    planner = {COPY: _copy, CLEAR: _clear, GRID: _grid, EDIT: _edit}[action]
    if action == GRID:
        wanted = guides.grid(*options)
        options = (wanted,)
    for glyph in glyphs[:1] if action == EDIT else glyphs:
        targets = guides.master_layers(glyph, masters)
        if any(is_view(layer) for _, layer in targets):
            raise ValueError("Choose a foreground layer to edit glyph guides.")
        planner(plan, glyph, targets, *options)
    if action == GRID:
        plan.rows.extend(("Grid", name, x, y, angle) for x, y, angle, name in wanted)
    blocked = guides.affected_auto_layers(source[0], {g.name for g, _, _ in plan.jobs})
    if blocked:
        plan.blocked = (
            "Cannot safely undo changes to automatic dependants — " + ", ".join(blocked)
        )
    if expected is not None:
        _check(plan, expected)
        writer = {CLEAR: rewrite.clear, GRID: guides.add_guides}.get(
            action, rewrite.replace_guides
        )
        result = writer(package, plan.jobs, action)
        plan.message = f"Updated guides on {result['layers']} layers."
        if action == CLEAR:
            plan.message = f"Removed {result['removed']} guides. {result['left']} could not be removed."
        elif action == GRID:
            plan.message = (
                f"Added {result['guides']} guides on {result['layers']} layers."
            )
    return plan
