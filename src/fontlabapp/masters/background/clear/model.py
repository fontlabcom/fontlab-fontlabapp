# this_file: src/fontlabapp/masters/background/clear/model.py
# SPDX-License-Identifier: Apache-2.0
"""Complete paired background-removal scopes from Pedro Arilla; see NOTICE.

Detached facts identify whole original mask objects. No paths, anchors or other
payload are rebuilt. Native mapping/history preservation needs separate proof.
"""

from dataclasses import dataclass
from typing import Any
from time import monotonic

from fontlabapp.masters.background.mask import shared_reason


@dataclass(frozen=True)
class Layer:
    """One physical layer and its observed background relationship."""

    glyph_id: int
    glyph: str
    identity: int
    name: str
    master: bool
    service: bool
    mask: bool
    auto: bool
    background: int | None  # id of a separate mask layer
    locked: bool = False
    embedded: bool = False  # the layer also holds a mask inside itself


@dataclass(frozen=True)
class Snapshot:
    """Ordered complete current-font layer mapping and dependency facts."""

    context: tuple
    masters: tuple[str, ...]
    layers: tuple[Layer, ...]
    dependencies: tuple
    glyphs: tuple = ()


@dataclass(frozen=True)
class Removal:
    """One original mask and every mapped foreground owner.

    ``mask_id`` is None for a mask embedded in its one foreground layer: such a
    mask has no identity of its own, and the layer's id must never be removed.
    """

    glyph_id: int
    glyph: str
    mask_id: int | None
    mask_name: str
    foreground_ids: tuple[int, ...]


def plan(
    source: Snapshot, masters: bool, deadline: float | None = None
) -> tuple[Removal, ...]:
    """Return the same safe removals as the preview, without its skip report."""
    deadline = monotonic() + 2 if deadline is None else deadline
    return eligible(source, masters, deadline)[0]


def _candidates(source: Snapshot, masters: bool, deadline: float) -> tuple[Removal, ...]:
    """Preserve font/layer order; reject unrepresentable relationships prewrite.

    A native fallback can share one mask between a master and an auxiliary.
    Removing that object in master-only mode would clear an excluded background.
    Unmapped native masks have no original per-layer counterpart; diagnose them
    rather than silently adopting or leaving them in an all-background action.
    """

    def checkpoint() -> None:
        if monotonic() >= deadline:
            raise TimeoutError("Background planning expired; refresh before clearing.")

    checkpoint()
    by_id = {row.identity: row for row in source.layers}
    if len(by_id) != len(source.layers):
        raise ValueError("Repeated layer identity has ambiguous ownership.")
    linked: dict[int, list[Layer]] = {}
    for row in source.layers:
        checkpoint()
        if row.mask or row.background is None:
            continue
        background = by_id.get(row.background)
        if (
            background is None
            or not background.mask
            or not background.service
            or background.glyph_id != row.glyph_id
            or background.glyph != row.glyph
        ):
            raise ValueError(
                "Background mapping is missing or has an invalid owner/role."
            )
        linked.setdefault(background.identity, []).append(row)
    if not masters and any(
        row.mask and row.identity not in linked for row in source.layers
    ):
        raise ValueError(
            "An unmapped background mask cannot identify its original layer."
        )
    result, seen = [], set()
    for row in source.layers:
        checkpoint()
        if row.mask or (masters and not row.master):
            continue
        if row.embedded:
            result.append(
                Removal(
                    row.glyph_id,
                    row.glyph,
                    None,
                    f"mask in {row.name}",
                    (row.identity,),
                )
            )
        if row.background is None or row.background in seen:
            continue
        owners = linked[row.background]
        seen.add(row.background)
        background = by_id[row.background]
        result.append(
            Removal(
                row.glyph_id,
                row.glyph,
                background.identity,
                background.name,
                tuple(owner.identity for owner in owners),
            )
        )
    checkpoint()
    return tuple(result)


def automatic_dependants(
    source: Snapshot, targets: set[str], deadline: float
) -> list[str]:
    """Fence transitive automatic dependencies without an unbounded graph walk."""
    reverse: dict[str, set[str]] = {}
    automatic: set[str] = set()
    for name, auto, bases in source.dependencies:
        if monotonic() >= deadline:
            raise TimeoutError("Background dependency scan expired.")
        if auto:
            automatic.add(name)
        for base in bases:
            if monotonic() >= deadline:
                raise TimeoutError("Background dependency scan expired.")
            reverse.setdefault(base, set()).add(name)
    return sorted(automatic.intersection(_reachable(reverse, targets, deadline)))


def _reachable(edges: dict[str, set[str]], targets: set[str], deadline: float) -> set[str]:
    affected, pending = set(targets), list(targets)
    while pending:
        if monotonic() >= deadline:
            raise TimeoutError("Background dependency scan expired.")
        for name in edges.get(pending.pop(), ()):
            if name not in affected:
                affected.add(name)
                pending.append(name)
    if monotonic() >= deadline:
        raise TimeoutError("Background dependency scan expired.")
    return affected


def eligible(source: Snapshot, masters: bool, deadline: float) -> tuple[tuple[Removal, ...], tuple[str, ...]]:
    """Use one plan for preview and writing, grouping both masks of each owner."""
    reasons: dict[int, str] = {}
    removals = _candidates(source, masters, deadline)
    by_id = {row.identity: row for row in source.layers}
    # Trace bases once, so an automatic sibling does not block a manual master.
    links: dict[str, set[str]] = {}
    bases = set()
    for name, auto, components in source.dependencies:
        if monotonic() >= deadline:
            raise TimeoutError("Background dependency scan expired.")
        links.setdefault(name, set()).update(components)
        if auto:
            bases.update(components)
    blocked = _reachable(links, bases, deadline)
    for item in removals:
        owners = [by_id[key] for key in item.foreground_ids]
        shared = ""
        if len(owners) > 1:
            shared = shared_reason((o.name, o.locked, o.auto) for o in owners)
            if masters and not shared and any(not owner.master for owner in owners):
                raise ValueError("Background is shared with an excluded auxiliary layer.")
        for owner in owners:
            identity = owner.identity
            if owner.locked:
                reasons[identity] = "foreground is locked"
            elif owner.auto:
                reasons[identity] = "automatic layer"
            elif shared:
                reasons[identity] = shared
            elif owner.glyph in blocked:
                reasons[identity] = "automatic dependant"
            elif item.mask_id is not None:
                mask = by_id[item.mask_id]
                if mask.locked or mask.auto:
                    reasons[identity] = "locked background" if mask.locked else "automatic background"
    accepted = tuple(item for item in removals if item.foreground_ids[0] not in reasons)
    skipped = tuple(
        f"{by_id[key].glyph} ({by_id[key].name}) — {reason}"
        for key, reason in reasons.items() if not masters or by_id[key].master
    )
    if monotonic() >= deadline:
        raise TimeoutError("Background planning expired.")
    return accepted, skipped


def _show(masters: bool) -> Any:
    """Open one independently owned scope through the shared App/Fly surface."""
    from fontlabapp import _native
    from fontlabapp.masters.background.clear.native import Backend
    from fontlabapp.masters.background.clear.ui import panel_type
    from fontlabapp.core.scripting import show_script_dialog

    qt = _native("PythonQt")
    key = "background_clear_masters" if masters else "background_clear_all"
    kind = panel_type(qt.QtCore, qt.QtGui, masters)
    return show_script_dialog(lambda parent: kind(parent, Backend()), key)


def show_all() -> Any:
    """Clear whole backgrounds across all layers of every current-font glyph."""
    return _show(False)


def show_masters() -> Any:
    """Clear whole backgrounds only on declared master layers, across the font."""
    return _show(True)
