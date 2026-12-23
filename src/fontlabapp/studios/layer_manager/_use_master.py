# this_file: src/fontlabapp/studios/layer_manager/_use_master.py
# SPDX-License-Identifier: Apache-2.0
"""Backups tab, Use as master mode: the Scriptmix "Use Layer As Master" (Scripts/Masters/).

Swap the roles of a chosen layer and the master layer it belongs to by
renaming only: the old master layer becomes "<Master> backup HH:MM:SS, DD/MM/YY",
the chosen layer takes the master name, and their masks follow FontLab's
mask-name rule. ``mask_name_for`` is the original's, verbatim,
and every original refusal is kept. The original wrote
"<Master>@ <time>", but FontLab 9.2 cuts a layer name at "@" on Undo and
Redo, which left two master layers. The backup name now follows the shared
rule (``masters.inspect.model.backup_layer_name``). Old "@" backups in the
glyphs are first renamed to plain backup names in an Undo step of their own,
because Undo of the swap also rewrites the names of the other layers. Host-mode deviation (disclosed): the original
promoted the layer selected in a Glyph window; here the tab lists the
selected glyphs' layers that belong to a master but are not its master
layer, and the "Layer" choice names the layer to promote. Use as master
writes the swap as ONE ``Layer Manager: use as master <subject>`` Undo
step through ``AppShell.history`` (names put back on failure, as the
original did).
"""

from collections.abc import Collection, Sequence
from datetime import datetime
from typing import Any


from .._kerning_ui import combo, get, row
from ._shared import (
    Modules,
    PlanTab,
    append_note,
    commit,
    ident,
    label as undo_label,
    result_dict,
)

masters_api = Modules("masters")
mask_api = Modules("masks")

TITLE = "Use Layer As Master"
STAMP_FORMAT = "%H:%M:%S, %d/%m/%y"
DEADLINE_SECONDS = 2.0


def mask_name_for(layer_name: str, masters: Sequence[str]) -> str:
    """Return the mask layer name FontLab expects for a body layer name.

    A single-master font keeps the mask of its master layer as plain "mask".
    Every other layer uses "mask.<layer name>".
    """
    if len(masters) == 1 and layer_name.lower() == masters[0].lower():
        return "mask"
    return f"mask.{layer_name}"


def _plain_backup(
    master: str, taken: Collection[str], suffix: str, masters: Sequence[str]
) -> str:
    """A shared-rule backup name without "@" whose mask name is free as well."""
    owners = [name[5:] for name in taken if name.lower().startswith("mask.")]
    return masters_api.backup_layer_name(master, [*taken, *owners], suffix, masters)


def master_of(name: str, masters: Sequence[str]) -> str | None:
    """The master of an alternate layer, or of a plain or old "@" backup."""
    return masters_api.associated_master(name, masters) or masters_api.backup_master(
        name, masters
    )


def plan_swap(
    master: str,
    chosen: str,
    taken: Collection[str],
    stamp: str,
    masters: Sequence[str],
    masks: tuple[bool, bool],
) -> list[tuple[str, str, str]]:
    """Return renames [(role, old name, new name)] in a safe order.

    `master` is the master layer name, `chosen` the layer to promote, `taken`
    all layer names of the glyph, `masks` tells if (master, chosen) own a mask.
    Raise ValueError when a new name would clash. Names are compared without case.
    """
    used = {name.lower() for name in taken}
    backup = _plain_backup(master, taken, stamp, masters)
    steps = []
    if masks[0]:
        steps.append(
            (
                "master mask",
                mask_name_for(master, masters),
                mask_name_for(backup, masters),
            )
        )
    steps.append(("master", master, backup))
    if masks[1]:
        steps.append(
            (
                "chosen mask",
                mask_name_for(chosen, masters),
                mask_name_for(master, masters),
            )
        )
    steps.append(("chosen", chosen, master))
    for role, old, new in steps:
        used.discard(old.lower())
        if new.lower() in used:
            raise ValueError(f"The {role} cannot take the name '{new}': it is in use.")
        used.add(new.lower())
    return steps


def _valid(layer: Any) -> bool:
    """True for a real native layer object."""
    return layer is not None and not layer.isNull and layer.isValid


def _mask_of(layer: Any, masters: Sequence[str]) -> Any | None:
    """Return the separate mask layer of a body layer, or None. Never create one.

    A mask embedded in the layer moves with it and needs no name of its own.
    Raise ValueError if the mask name does not follow the FontLab rule.
    """
    mask = mask_api.separate(layer)
    if mask is None:
        return None
    expected = mask_name_for(str(layer.name), masters)
    if str(mask.name).lower() != expected.lower():
        raise ValueError(
            f"The background of '{layer.name}' is named '{mask.name}', not '{expected}'."
        )
    return mask


def candidates(glyphs: Sequence[Any], masters: Sequence[str]) -> list[str]:
    """Sorted names of the body layers that belong to a master but are not its master layer."""
    found = set()
    for glyph in glyphs:
        for layer in glyph.layers:
            name = str(layer.name)
            master = master_of(name, masters)
            if (
                master is not None
                and name != master
                and not layer.isMaskLayer
                and not layer.isService
            ):
                found.add(name)
    return sorted(found)


def _at_layers(
    glyph: Any, masters: Sequence[str]
) -> list[tuple[Any, str | None, bool, Any | None]]:
    """[(layer, master, clash, mask)] for the "@" layers of ``glyph`` that Undo can cut.

    ``clash`` tells if the name cut at "@" is the (cut) name of another layer.
    ``mask`` is the separate mask that must be renamed with the layer; a mask
    with another name is left alone.
    """
    cut = [
        str(x.name) if x.autoLayer else str(x.name).split("@", 1)[0]
        for x in glyph.layers
    ]
    found = []
    for layer, base in zip(glyph.layers, cut, strict=True):
        name = str(layer.name)
        if "@" not in name or layer.isMaskLayer or layer.isService or layer.autoLayer:
            continue
        master = masters_api.backup_master(name, masters)
        clash = [x.lower() for x in cut].count(base.lower()) > 1
        if master is None and not clash:
            continue
        mask = mask_api.separate(layer)
        if mask is not None and (
            str(mask.name).lower() != mask_name_for(name, masters).lower()
        ):
            mask = None
        found.append((layer, master, clash, mask))
    return found


def _locked_at(glyph: Any, masters: Sequence[str]) -> str | None:
    """The locked "@" layer or mask of ``glyph`` that makes Undo unsafe, or None."""
    for layer, _, clash, mask in _at_layers(glyph, masters):
        if layer.isLocked:
            if clash:
                return str(layer.name)
        elif mask is not None and mask.isLocked:
            return str(mask.name)
    return None


def _without_at(
    glyph: Any, taken: Sequence[str], masters: Sequence[str]
) -> list[tuple[Any, str]]:
    """[(layer or mask, plain name)] for the unlocked "@" layers of ``glyph``."""
    renames, used = [], list(taken)
    for layer, master, _, mask in _at_layers(glyph, masters):
        if layer.isLocked:
            continue
        base, suffix = str(layer.name).split("@", 1)
        suffix = suffix.replace("@", "_").strip() or "old"
        if master is None:
            plain = _free_name(f"{base} {suffix}", used)
        else:
            plain = _plain_backup(master, used, suffix, masters)
        used.append(plain)
        if mask is not None:
            renames.append((mask, mask_name_for(plain, masters)))
        renames.append((layer, plain))
    return renames


def _free_name(name: str, taken: Collection[str]) -> str:
    """``name``, or ``name (2)`` and so on; its mask name is free as well."""
    used = {x.lower() for x in taken}
    free, number = name, 2
    while free.lower() in used or f"mask.{free}".lower() in used:
        free, number = f"{name} ({number})", number + 1
    return free


def plan_layers(
    package: Any,
    names: Sequence[str],
    layer_name: str,
    stamp: str,
    skipped: list[tuple[str, str]] | None = None,
) -> list[dict[str, Any]]:
    """The original ``plan()`` for layer ``layer_name`` of each glyph in ``names`` that has it.

    The per-layer checks and refusals are the original's, verbatim (the
    selection capture is replaced by the chosen layer name). A glyph with a
    locked "@" layer that Undo would cut to an existing name goes to ``skipped``
    as (glyph name, layer name); ValueError when no other glyph is left.
    """
    masters = tuple(str(name) for name in package.masters)
    jobs = []
    skipped = [] if skipped is None else skipped
    for glyph_name in dict.fromkeys(names):
        glyph = package.findName(glyph_name)
        if glyph is None or glyph.isNull:
            continue
        chosen = glyph.findLayer(layer_name)
        if not _valid(chosen):
            continue
        locked = _locked_at(glyph, masters)
        if locked is not None:
            skipped.append((str(glyph.name), locked))
            continue
        master = master_of(layer_name, masters)
        if master is None:
            raise ValueError(
                f"Layer '{layer_name}' of '{glyph_name}' belongs to no master."
            )
        if layer_name == master:
            raise ValueError(
                f"Layer '{layer_name}' of '{glyph_name}' is already the master layer."
            )
        old = glyph.findLayer(master)
        if not _valid(old):
            raise ValueError(f"'{glyph_name}' has no master layer '{master}'.")
        for layer in (chosen, old):
            if (
                layer.isMaskLayer
                or layer.isService
                or layer.autoLayer
                or layer.isLocked
            ):
                raise ValueError(
                    f"Layer '{layer.name}' of '{glyph_name}' is locked, automatic, "
                    "a mask or a service layer."
                )
            if _valid(layer.getImgLayer(False)):
                raise ValueError(
                    f"Layer '{layer.name}' has an image layer; not supported."
                )
        old_mask, new_mask = _mask_of(old, masters), _mask_of(chosen, masters)
        taken = [str(x.name) for x in glyph.layers]
        steps = plan_swap(
            master,
            layer_name,
            taken,
            stamp,
            masters,
            (old_mask is not None, new_mask is not None),
        )
        targets = {
            "master": old,
            "chosen": chosen,
            "master mask": old_mask,
            "chosen mask": new_mask,
        }
        first = _without_at(glyph, [*taken, *(new for _, _, new in steps)], masters)
        jobs.append(
            {"glyph": glyph, "steps": steps, "targets": targets, "first": first}
        )
    if skipped and not jobs:
        raise ValueError(
            _unlock_text(skipped[0][1]) if len(skipped) == 1 else _skip_text(skipped)
        )
    return jobs


def _unlock_text(layer_name: str) -> str:
    return f"Unlock '{layer_name}' first."


def _skip_text(skipped: Sequence[tuple[str, str]]) -> str:
    """Name each skipped glyph and the layer to unlock."""
    return "Skipped " + " ".join(
        f"{glyph}: {_unlock_text(name)}" for glyph, name in skipped
    )


def apply_renames(
    tool: Any, jobs: Sequence[dict[str, Any]], title: str = TITLE
) -> dict[str, Any] | None:
    """Swap all planned layers in ONE Undo step; None when refused.

    Old "@" backups first lose the "@" in a step named ``Before <title>``, so
    that no name is left that Undo of the swap can cut.
    """
    legacy = [(job["glyph"], job["first"]) for job in jobs if job.get("first")]
    if legacy and _rename(tool, legacy, f"Before {title}") is None:
        return None
    swaps = [
        (job["glyph"], [(job["targets"][role], new) for role, _, new in job["steps"]])
        for job in jobs
    ]
    return _rename(tool, swaps, title)


def _rename(
    tool: Any, work: Sequence[tuple[Any, list[tuple[Any, str]]]], title: str
) -> dict[str, Any] | None:
    """One Undo step of (layer, new name); put the names back on failure (the original's)."""
    pairs = [pair for _, renames in work for pair in renames]

    def mutate() -> Sequence[Any]:
        done: list[tuple[Any, str]] = []
        try:
            for layer, new in pairs:
                old = str(layer.name)
                layer.name = new
                done.append((layer, old))
                if str(layer.name) != new:
                    raise RuntimeError(
                        f"FontLab kept the name '{layer.name}' instead of '{new}'."
                    )
        except Exception:
            for layer, old in reversed(done):
                layer.name = old
            raise
        return ()

    layers, glyphs = [layer for layer, _ in pairs], [glyph for glyph, _ in work]
    done = commit(tool, title, layers, glyphs, mutate)
    return None if done is None else result_dict(done)


class UseMasterPanel(PlanTab):
    """Layer choice, the rename table, Use selection and Use as master."""

    ACTION = "Use as master"
    APPLY_HELP = (
        "Renames the chosen layer as the master in each listed glyph and keeps the old master with a dated name. "
        "The swap is one Undo step. Old backups with @ in the name are renamed first, as a separate step."
    )
    HEADERS = ("Glyph", "Role", "Layer", "Renamed to")
    NO_FONT_TEXT = "Select a glyph first."
    NO_LAYER = "No backup or alternate layer in these glyphs."
    STATUS_REFUSALS = (NO_LAYER,)

    def build_controls(self, form: Any) -> None:
        self.stamp = datetime.now().astimezone().strftime(STAMP_FORMAT)
        self.layer = row(
            self.widget,
            form,
            "Layer",
            combo(self.widget, [], self.contain(self.redraw)),
            "The alternate or backup layer renamed to become the master layer. The old master is kept with a dated name.",
        )

    def bind(self) -> None:
        super().bind()
        package = self.tool.shell.package()
        if package is None:
            return
        glyphs = [
            g
            for g in (package.findName(n) for n in self.names)
            if g is not None and not g.isNull
        ]
        chosen = str(get(self.layer.currentText))
        names = candidates(glyphs, [str(m) for m in package.masters])
        self.layer.blockSignals(True)
        self.layer.clear()
        for name in names:
            self.layer.addItem(name)
        if chosen in names:
            self.layer.setCurrentIndex(names.index(chosen))
        self.layer.blockSignals(False)

    def redraw(self) -> None:
        """A new list gets a new backup stamp; Apply writes the names the list shows."""
        self.stamp = datetime.now().astimezone().strftime(STAMP_FORMAT)
        super().redraw()

    def plan(self) -> list[dict[str, Any]]:
        package = self.bound()
        if not self.names:
            raise ValueError("Select a glyph first.")
        if get(self.layer.count) == 0:
            raise ValueError(self.NO_LAYER)
        self.skipped: list[tuple[str, str]] = []
        return plan_layers(
            package,
            self.names,
            str(get(self.layer.currentText)),
            self.stamp,
            self.skipped,
        )

    def rows(self, items: list[dict[str, Any]]) -> list[tuple]:
        return [
            (str(job["glyph"].name), old, (role, old, new))
            for job in items
            for role, old, new in job["steps"]
        ] + [
            (glyph, None, ("skipped", name, _unlock_text(name)))
            for glyph, name in self.skipped
        ]

    def key(self, items: list[dict[str, Any]]) -> Any:
        return tuple(self.rows(items)), tuple(
            ident(t) for job in items for t in job["targets"].values()
        )

    def summary(self, items: list[dict[str, Any]]) -> str:
        if not items:
            return "Nothing to swap"
        text = (
            f"{len(items)} glyph(s) will use “{get(self.layer.currentText)}” as master"
        )
        return f"{text}. {_skip_text(self.skipped)}" if self.skipped else text

    def write(self, items: list[dict[str, Any]]) -> str | None:
        captured = apply_renames(
            self.tool,
            items,
            undo_label("use as master", [j["glyph"].name for j in items]),
        )
        if captured is None:
            return None
        text = "; ".join(f"{job['glyph'].name}: '{job['steps'][-1][1]}' is now the master layer"
                         for job in items)  # fmt: skip
        if any(job["first"] for job in items):
            text += (
                ". The @ was first removed from old backup names. Undo only one step: "
                "FontLab cuts layer names at @ when it undoes that rename"
            )
        if self.skipped:
            text += f". {_skip_text(self.skipped)}"
        return append_note(text, captured)


__all__ = ["STAMP_FORMAT", "TITLE", "UseMasterPanel", "apply_renames", "candidates", "mask_name_for", "master_of", "plan_layers",
           "plan_swap"]  # fmt: skip
