# this_file: src/fontlabapp/masters/background/clear/native.py
# SPDX-License-Identifier: Apache-2.0
"""Remove original background objects after whole-font mapping preflight.

Retain original layer order and embedded shapes for recovery. A failed
write is finalized once, with any recovery failures reported alongside it.
Native full-font history, metadata and reopen qualification remains separate.
"""

from threading import current_thread, main_thread
from time import monotonic
from typing import Any

import fontlabapp.core.edit_guards as edit_guards
import fontlabapp.masters.background.mask as masks
from fontlabapp import _native
from fontlabapp.glyphs.catalog.native import _context, _stamp
from fontlabapp.masters.background.clear.model import Snapshot, eligible
from fontlabapp.masters.background.model import skip_status
from fontlabapp.masters.background.clear.capture import check, read
from fontlabapp.core.scripting import current_package


def layer_ids(glyph: Any, deadline: float) -> tuple[int, ...]:
    """Read complete surviving order with a checkpoint before every native entry."""
    check(deadline)
    result = []
    for layer in glyph.layers:
        check(deadline)
        result.append(int(layer.id))
    return tuple(result)


def expected_survivors(work: list, owners: dict, deadline: float) -> dict:
    """Group removals once; prepare complete expected order before any history."""
    check(deadline)
    removed: dict[int, set[int]] = {}
    for glyph, mask in work:
        check(deadline)
        gone = removed.setdefault(int(glyph.id), set())
        if not masks.is_view(mask):  # a view has the id of its surviving owner
            gone.add(int(mask.id))
    expected = {}
    for identity, glyph in owners.items():
        check(deadline)
        expected[identity] = tuple(
            identity_
            for identity_ in layer_ids(glyph, deadline)
            if identity_ not in removed[identity]
        )
    check(deadline)
    return expected


class PartialWriteError(RuntimeError):
    """An attempted batch failed; never represent it as successful or rolled back."""

    def __init__(self, attempted: int, removed: int, errors: list[str]) -> None:
        self.attempted, self.removed = attempted, removed
        super().__init__(
            f"Background clearing failed after {attempted} attempts, "
            f"{removed} confirmed removals. Recovery attempted. "
            "One Undo step without effect may remain. Check backgrounds and Undo history. "
            + "; ".join(errors)
        )


class Backend:
    """Bind the original current font; keep scans and writer preparation bounded."""

    def __init__(self) -> None:
        self._identity: tuple | None = None

    def capture(self, deadline: float | None = None) -> Snapshot | None:
        """Double-read complete ordered facts without creating background layers."""
        deadline = monotonic() + 2 if deadline is None else deadline
        check(deadline)
        if current_thread() is not main_thread():
            raise RuntimeError("Background tools require the FontLab UI thread.")
        package = current_package()
        if package is None:
            if self._identity is not None:
                raise ValueError("Reopen the tool for its original font.")
            return None
        context, package, font = _context(deadline)
        identity = (int(package.id), int(package.fgId))
        if self._identity is not None and identity != self._identity:
            raise ValueError("Reopen the tool for its original font.")
        masters = tuple(package.masters)
        first = read(package, font, deadline, _stamp)
        second = read(package, font, deadline, _stamp)
        after, _, _ = _context(deadline)
        if first != second or context != after or masters != tuple(package.masters):
            raise ValueError("Font changed during capture; refresh the complete table.")
        self._identity = identity
        return Snapshot(context, masters, *first)

    def apply(
        self,
        source: Snapshot,
        masters: bool,
        *,
        disclosure: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Remove entire original masks in source order with one final notification."""
        status = {"pending_updates": (), "pending_note": ""}
        edit_guards.disclose(status, disclosure)
        deadline = monotonic() + 2
        if self.capture(deadline=deadline) != source:
            raise ValueError("Background table is stale; refresh before clearing.")
        removals, skipped = eligible(source, masters, deadline)
        report = skip_status(skipped)
        check(deadline)
        if not removals:
            if len(skipped) == 1:
                raise ValueError(report["skip_note"])
            return {"backgrounds": 0, "glyphs": 0, "layers": 0, **status, **report}
        resolved = {fact[1]: fact[5] for fact in source.glyphs}
        for item in removals:
            if item.mask_id is None:
                continue
            if resolved[item.glyph_id] == item.mask_id:
                raise ValueError(
                    "An active background cannot be removed while preserving the active layer."
                )
        native = _native("fontlab")
        package = current_package()
        glyphs, layers = {}, {}
        for fact in source.glyphs:
            check(deadline)
            glyph = package.findFgId(fact[0])
            glyphs[fact[1]] = glyph
            for layer in glyph.layers:
                check(deadline)
                layers[int(layer.id)] = layer
        work, foregrounds, owners = [], {}, {}
        for item in removals:
            check(deadline)
            glyph = glyphs[item.glyph_id]
            mask = (
                masks.embedded(layers[item.foreground_ids[0]])
                if item.mask_id is None
                else layers[item.mask_id]
            )
            if mask is None:
                raise ValueError("Background mapping changed before clearing.")
            work.append((glyph, mask))
            owners[item.glyph_id] = glyph
            for identity in item.foreground_ids:
                foregrounds.setdefault(identity, layers[identity])
        stamp = _native("PythonQt").QtCore.QDateTime.currentDateTimeUtc()
        notifier = native.flItems()
        objects = [*foregrounds.values(), *owners.values()]
        expected = expected_survivors(work, owners, deadline)
        if self.capture(deadline=deadline) != source:
            raise ValueError("Background mapping changed before history preparation.")
        check(deadline)
        edit_guards.require_history_scope(list(owners.values()), native=native)
        ids = edit_guards.pending_updates(native)
        status = {"pending_updates": ids, "pending_note": edit_guards.pending_note(ids)}
        edit_guards.disclose(status, disclosure)
        for obj in objects:
            check(deadline)
            obj.checkInitHistoryState(0)
        result = self._remove(
            work, foregrounds, owners, objects, notifier, stamp, deadline, expected
        )
        return {**result, **status, **report}

    @staticmethod
    def _remove(
        work: list,
        foregrounds: dict,
        owners: dict,
        objects: list,
        notifier: Any,
        stamp: Any,
        deadline: float,
        expected: dict | None = None,
    ) -> dict[str, int]:
        """Finalize any attempted batch once, including exceptional native outcomes."""
        attempted = removed = 0
        failures: list[tuple[str, BaseException]] = []
        check(deadline)
        expected = (
            expected_survivors(work, owners, deadline) if expected is None else expected
        )
        originals, views = {}, []
        try:
            for identity, glyph in owners.items():
                check(deadline)
                originals[identity] = (list(glyph.layers), glyph.lastModified)
            for _, mask in work:
                check(deadline)
                if masks.is_view(mask):
                    views.append((mask, list(mask.shapes)))
            for glyph, mask in work:
                check(deadline)
                attempted += 1
                if masks.is_view(mask):
                    masks.remove(glyph, mask)
                else:
                    glyph.removeLayer(mask)
                    if int(mask.id) in layer_ids(glyph, deadline):
                        raise RuntimeError(
                            "Native background removal did not take effect."
                        )
                removed += 1
            for identity, glyph in owners.items():
                if layer_ids(glyph, deadline) != expected[identity]:
                    raise RuntimeError("Surviving layer identity/order changed.")
            for layer in foregrounds.values():
                if masks.find(layer) is not None:
                    raise RuntimeError("Background fallback remains after clearing.")
        except BaseException as error:  # retain interruption identity through cleanup
            failures.append(("", error))
        finally:
            if attempted:
                for glyph in owners.values():
                    try:
                        glyph.lastModified = stamp
                    except BaseException as error:
                        failures.append(("Pre-notification date: ", error))
                recovered = bool(failures)
                if recovered:
                    _restore(owners, originals, views, failures)
                try:
                    notifier.notifyChangesApplied("Clear backgrounds", objects)
                except BaseException as error:
                    failures.append(("Final notification: ", error))
                for identity, glyph in owners.items():
                    try:
                        glyph.lastModified = originals[identity][1] if failures else stamp
                    except BaseException as error:
                        failures.append(("Post-notification date: ", error))
                if failures and not recovered:
                    _restore(owners, originals, views, failures)
                if failures:
                    for identity, glyph in owners.items():
                        try:
                            original = originals[identity][1]
                            if glyph.lastModified != original:
                                glyph.lastModified = original
                        except BaseException as error:
                            failures.append(("Date recovery: ", error))
        for _, error in failures:
            if not isinstance(error, Exception):
                if attempted:
                    for phase, other in failures:
                        if other is not error:
                            error.add_note(f"{phase}{type(other).__name__}: {other}")
                    error.add_note(
                        f"Background clearing interrupted after {attempted} attempts, "
                        f"{removed} confirmed removals. Recovery attempted. "
                        "One Undo step without effect may remain. Check backgrounds and Undo history."
                    )
                raise error
        errors = [phase + str(error) for phase, error in failures]
        if errors and not attempted:
            raise RuntimeError(
                "No background removal was attempted: " + "; ".join(errors)
            )
        if errors:
            raise PartialWriteError(attempted, removed, errors) from failures[0][1]
        return {
            "backgrounds": removed,
            "glyphs": len(owners),
            "layers": len(foregrounds),
        }


def _restore(owners: dict, originals: dict, views: list, failures: list) -> None:
    """Restore the actual objects, including a removal that mutated before raising."""
    for view, shapes in reversed(views):
        try:
            # Assigning owner.mask would overwrite a separate mask on an empty view.
            if not view.shapes:
                for shape in shapes:
                    view.addShape(shape)
            if [s.id for s in view.shapes] != [s.id for s in shapes]:
                raise RuntimeError("Embedded mask shape identity or order changed.")
        except BaseException as error:
            failures.append(("Embedded mask recovery: ", error))
    for identity, glyph in owners.items():
        try:
            layers = originals[identity][0]
            before = [layer.id for layer in layers]
            if [layer.id for layer in glyph.layers] != before:
                glyph.setLayers(layers)
                if [layer.id for layer in glyph.layers] != before:
                    raise RuntimeError("Layer identity or order changed.")
        except BaseException as error:
            failures.append(("Separate mask recovery: ", error))
