# this_file: src/fontlabapp/masters/background/transaction.py
# SPDX-License-Identifier: Apache-2.0
"""One scoped background history operation, explicit recovery and paint restore.

No global Undo, preference writer, Output operation, event pump or UpdateAll.
Native full-font/cache/history/reopen qualification remains pending.
"""

from typing import Any

import fontlabapp.masters.background.mask as masks
from fontlabapp.contours.angularizzle._native_write import swap
from fontlabapp.core.edit_guards import require_history_scope
from fontlabapp.core.scripting import _native_id
from fontlabapp.masters.background.records import check
from fontlabapp.qt.properties import value


class BackgroundWriteError(RuntimeError):
    """Failed native boundary; inspect retained errors before any further edit."""

    def __init__(self, errors: list, attempted: bool):
        super().__init__(
            "Background edit failed. Changes may remain after recovery. "
            "One Undo step without effect may remain. "
            "Review the retained errors and native history before reopening."
        )
        self.errors = tuple(errors)
        self.geometry_recovery_attempted = attempted


def _recover(job: Any) -> None:
    target = job.target
    if job.created is not None:
        masks.remove(target.glyph, job.created)
    elif target.mask is not None:
        swap(target.mask, tuple(reversed(job.attempted)), rollback=True)
        if job.replace and not masks.is_view(target.mask):
            target.mask.clearAnchors()
            for anchor in job.anchors:
                target.mask.addAnchor(anchor)
            target.mask.removeGuides(True, True)
            target.mask.appendGuidelines(list(job.guides))
        target.mask.changed()
        if target.mask.update() is False:
            raise RuntimeError("Background recovery cache update failed.")
    target.foreground.isVisible = target.visible
    target.glyph.activeLayer = target.active


def _write(job: Any, deadline: float) -> Any:
    target = job.target
    mask = target.mask
    if mask is None:
        try:
            mask = target.foreground.getMaskLayer(True)
        finally:
            # Even a setter that creates then raises must be recovered. A new
            # embedded mask is not found again before it holds a shape.
            job.created = masks.find(target.foreground)
            if job.created is None and masks.is_view(mask):
                job.created = mask
            target.foreground.isVisible = target.visible
            target.glyph.activeLayer = target.active
        if mask is None or not mask.isValid:
            raise RuntimeError("FontLab could not create the required background.")
    check(deadline)
    if job.replace and not masks.is_view(mask):  # a view would clear its owner's
        mask.clearAnchors()
        mask.removeGuides(True, True)
    for replacement in job.replacements:
        # Include a setter that changes state before raising, but never undo
        # later entries whose original shapes are still attached.
        job.attempted.append(replacement)
        swap(mask, (replacement,), deadline=deadline)
    mask.changed()
    if mask.update() is False:
        raise RuntimeError("Background cache update failed.")
    return mask


def publish(jobs: tuple, native: Any, qt: Any, deadline: float, label: str) -> None:
    """Keep original component history objects and one final layer/glyph batch."""
    glyphs = {int(j.target.glyph.id): j.target.glyph for j in jobs}
    require_history_scope(list(glyphs.values()), native=native)
    dates = {key: glyph.lastModified for key, glyph in glyphs.items()}
    history = []
    for job in jobs:
        for _index, shape, _new in job.replacements:
            if shape is None:
                continue
            if shape.isComponent:
                data = shape.shapeData
                history.extend((shape, data))
                if data.builder is not None:
                    history.append(data.builder)
    layers = [layer for job in jobs if (layer := job.target.history_layer) is not None]
    for item in layers + list(glyphs.values()):
        check(deadline)
        item.checkInitHistoryState(0)
    window = native.MainWindow()
    previous = bool(value(window, "updatesEnabled"))
    stamp = qt.QtCore.QDateTime.currentDateTimeUtc()
    errors = []
    attempted = []

    def restore() -> None:
        for job in reversed(attempted):
            try:
                _recover(job)
            except BaseException as recovery:
                errors.append(recovery)

    try:
        window.setUpdatesEnabled(False)
        for job in jobs:
            check(deadline)
            job.attempted = []
            attempted.append(job)
            _write(job, deadline)
        check(deadline)
    except BaseException as error:  # noqa: BLE001 - retain interruption and recovery errors
        errors.append(error)
    finally:
        for glyph in glyphs.values():
            try:
                glyph.lastModified = stamp
            except BaseException as error:  # noqa: BLE001 - retain interruption and recovery errors
                errors.append(error)
        recovered = bool(errors)
        if recovered:
            restore()
        try:
            current = layers + [
                j.created
                for j in jobs
                if j.created is not None
                and not masks.is_view(j.created)
                and any(_native_id(layer) == _native_id(j.created) for layer in j.target.glyph.layers)
            ]
            native.flItems().notifyChangesApplied(
                label, history + current + list(glyphs.values()), True
            )
        except BaseException as error:  # noqa: BLE001 - retain interruption and recovery errors
            errors.append(error)
        finally:
            for glyph in glyphs.values():
                try:
                    glyph.lastModified = stamp
                except BaseException as error:  # noqa: BLE001 - retain interruption and recovery errors
                    errors.append(error)
            try:
                window.setUpdatesEnabled(previous)
            except BaseException as error:  # noqa: BLE001 - retain interruption and recovery errors
                errors.append(error)
    if errors:
        if not recovered:
            restore()
        for key, glyph in glyphs.items():
            try:
                if glyph.lastModified != dates[key]:
                    glyph.lastModified = dates[key]
            except BaseException as recovery:
                errors.append(recovery)
        raise BackgroundWriteError(errors, bool(attempted)) from errors[0]
