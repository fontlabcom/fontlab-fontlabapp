# this_file: src/fontlabapp/contours/nodes/duplicator/native.py
# SPDX-License-Identifier: Apache-2.0
"""Immediate native edit boundary for all three complete source policies.

Bounded twice-read source checks precede detached staging and one native history
operation. Exact whole-font Apply/Undo/Redo/save/reopen and selection-order native
qualification remain required; standalone tests are not that proof.
"""

from dataclasses import replace
from time import monotonic
from typing import Any

import fontlabapp.core.history.glyphs as history  # noqa: PLR0402 - the package __getattr__ is native
from fontlabapp import _native
from fontlabapp.contours.nodes.duplicator._capture import (
    capture,
    check,
    guard_dependencies,
    read_layer,
)
from fontlabapp.contours.nodes.duplicator._write import (
    WriteError,
    publish,
    representable,
    stage,
    verify,
)
from fontlabapp.contours.nodes.duplicator.model import Mode, plan
from fontlabapp.core import linked_metrics as links
from fontlabapp.core.edit_guards import (
    pending_note,
    pending_updates,
    require_history_scope,
)


def _glyph_names(captured: Any) -> list[str]:
    """Names of the glyphs whose layers a capture would edit."""
    return sorted({str(glyph.name) for glyph, _ in captured.bound.values()})


def execute(
    mode: Mode,
    *,
    native: Any = None,
    qt: Any = None,
    provider: Any = None,
    deadline: float | None = None,
    report: bool = True,
    expected: Any = None,
) -> dict:
    """Duplicate immediately; publish a complete result only after verification."""
    if mode not in ("current", "all", "handles"):
        raise ValueError("Unknown Node Duplicator profile.")
    deadline = monotonic() + 3 if deadline is None else deadline
    native, qt = native or _native("fontlab"), qt or _native("PythonQt")
    queued = pending_updates(native)
    before = capture(mode, deadline, native, provider)
    if expected is not None and before._preview_facts() != expected._preview_facts():
        shown, now = _glyph_names(expected), _glyph_names(before)
        if shown != now:
            raise ValueError(
                f"The preview shows {', '.join(shown)}, but {', '.join(now)} is selected now. Preview again."
            )
        raise ValueError("Node duplication preview changed; preview again.")
    result = plan(before.source, mode)
    layer_names = {row[0]: row[1] for row in before.metadata}
    glyph_names = {row[1]: row[0] for row in before.dependencies}
    skipped_labels = tuple(
        (glyph_names[layer], layer_names[layer], path, node)
        for _, layer, path, node in result.skipped
    )
    check(deadline)
    changed = {o.layer for o in result.operations}
    names = {str(before.bound[k][0].name) for k in changed}
    guard_dependencies(before.dependencies, changed, names)
    representable(before, result)
    if result.operations:
        owners = {int(before.bound[key][0].id): before.bound[key][0] for key in changed}
        require_history_scope(list(owners.values()), native=native)
        check(deadline)
    staged = stage(before, result, native, qt, deadline)
    if capture(mode, deadline, native, provider) != before:
        raise ValueError(
            "Node duplication source, selection or context changed before history."
        )
    linked, undo_note = {}, ""
    if result.operations:
        left_out = history._left_out(
            [before.bound[key][1] for key in changed],
            [before.bound[key][0] for key in changed],
            history.auto_facts(
                (name, auto, tuple(base for _, base, _ in shapes if base))
                for name, _, auto, shapes in before.dependencies
            ),
        )
        originals = {
            key: links._nonzero_anchors(before.bound[key][1]) for key in changed
        }
        targets = {}
        attached = publish(before, result, staged, native, qt, deadline, linked=targets)
        undo_note = history._undo_note(left_out)
        try:
            for row in result.layers:
                check(deadline)
                if row.key not in before.native_nodes:
                    continue
                glyph, layer = before.bound[row.key]
                target = targets.get(row.key)
                if target is not None:
                    links.shift(
                        target, layer, tolerance=0, original_anchors=originals[row.key]
                    )
                    linked[str(glyph.name)] = target.formulas
                _, facts, _ = read_layer(
                    layer, glyph, deadline, reference_only=not row.target
                )
                previous = next(f for f in before.metadata if f[0] == row.key)
                if facts[:7] != previous[:7]:
                    raise ValueError(
                        "Captured layer or shape metadata changed during insertion."
                    )
                for p, path in enumerate(row.paths):
                    check(deadline)
                    contour = before.native_nodes[row.key][("path", p)]
                    actual = tuple(contour.nodes())
                    expected_ids = tuple(
                        int(staged[n.key].id) if n.key in staged else n.key
                        for n in path.nodes
                    )
                    if (
                        tuple(int(n.id) for n in actual) != expected_ids
                        or bool(contour.closed) != path.closed
                    ):
                        raise ValueError(
                            "Native post-write topology differs from the complete plan."
                        )
                    for node, expected in zip(actual, path.nodes, strict=True):
                        check(deadline)
                        if target is not None:
                            # Geometry was verified in glyph space. Keep the exact copy checks below.
                            expected = replace(
                                expected, x=node.position.x(), y=node.position.y()
                            )
                        if expected.key in staged:
                            verify(node, expected)
                        else:
                            old = before.native_nodes[row.key][expected.key]
                            # Old handles alias actual: immutable records, not wrapper
                            # self-comparison, establish retained raw geometry/metadata.
                            from fontlabapp.contours.nodes.duplicator._capture import (
                                node_record,
                            )

                            raw = dict(
                                before.metadata[
                                    next(
                                        i
                                        for i, m in enumerate(before.metadata)
                                        if m[0] == row.key
                                    )
                                ][7]
                            )
                            if (
                                int(old.nodeState) != raw[expected.key]
                                or node_record(old, expected.kind) != expected
                            ):
                                raise ValueError(
                                    "An original node changed during insertion."
                                )
            check(deadline)
        except BaseException as error:
            raise WriteError(
                (error,), pending_nodes=attached, history_finalized=True
            ) from error
    outcome = {
        "profile": mode,
        "inserted": result.inserted,
        "skipped": result.skipped,
        "skipped_labels": skipped_labels,
        "skipped_layers": before.skipped_layers,
        "no_selection_message": result.no_selection_message,
        "native_acceptance": False,
        "pending_updates": queued,
        "pending_note": pending_note(queued),
    }
    if linked:
        outcome["linked"] = linked
    if undo_note:
        outcome["undo_note"] = undo_note
    if report and (
        result.no_selection_message
        or result.skipped
        or before.skipped_layers
        or queued
        or linked
        or undo_note
    ):
        from fontlabapp.contours.nodes.duplicator.ui import show_result

        show_result(outcome)
    return outcome


# Public entry point for the newly exposed original actions. Older rescued
# adapters lack this name, so those menu files cannot silently use stale guards.
duplicate_selected_nodes = execute
