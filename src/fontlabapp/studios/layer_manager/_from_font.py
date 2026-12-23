# this_file: src/fontlabapp/studios/layer_manager/_from_font.py
# SPDX-License-Identifier: Apache-2.0
"""Deliver tab, mode "Copy layers from font": the Examples "Copy Layers From Font" (Scripts/Tools/).

The current font is the destination; the source font is chosen from the
open fonts. Map source and destination layer names, choose a collision
mode, press Preview, inspect the kept rows, confirm, then Copy. Copy
re-surveys both fonts and refuses a plan that differs from the Preview
("Source or destination changed; Preview again."), then writes ONE
``Layer Manager: copy layers from font <subject>`` Undo step in the
destination through ``AppShell.history`` with the destination window
guards (``window=``). The source is only read. The name checks, font
resolution, capture, survey and clone repair are the original's,
verbatim. Native cross-font Undo and Redo are not qualified here
(Scriptmix TODO, T29).
"""

import math
from time import monotonic
from typing import Any

import fontlabapp.core.history.glyphs as history  # noqa: PLR0402 - the package __getattr__ is native

from fontlabapp.qt.help import set_help

from .._kerning import Tool
from .._kerning_ui import Panel, button, combo, get, line_edit, plural, row as form_row
from ._shared import (
    bar_actions,
    bar_text,
    Modules,
    Qt,
    commit,
    font_selection,
    label as undo_label,
    refusal_text,
    require_visible,
    user_text,
)

anchors = Modules("anchors")
copies = Modules("contour_copy")
guards = Modules("guards")
scripting = Modules("scripting")
writer = Modules("layers")
fl = Modules("fontlab")
mask_api = Modules("masks")

TITLE, KEY = "Copy Layers From Font", "copy_layers_from_font"
MODES = ("Overwrite", "Incoming + suffix", "Destination + suffix", "Mask")


def checked_name(name: str) -> str:
    """Reject recipe, temporary and lossy text syntax before any write."""
    if (
        not name.strip()
        or "@" in name
        or "#" in name
        or name.startswith("|temp|")
        or name.casefold().startswith(("mask", "img.", "bw."))
        or any(ord(c) < 32 or c in "\u00a0\u2028\u2029" for c in name)
    ):
        raise ValueError(
            "Use a nonempty layer name without @, #, |temp| or reserved mask/img./bw. prefixes."
        )
    return name


def collision(
    name: str, suffix: str, mode: str, exists: bool
) -> tuple[str, str | None]:
    """Return the incoming name and optional destination backup name."""
    if mode not in MODES:
        raise ValueError("Choose a listed collision mode.")
    if mode in MODES[1:3] and not suffix:
        raise ValueError("Enter a nonempty suffix.")
    if mode == "Incoming + suffix":
        return checked_name(name + suffix), None
    return checked_name(name), checked_name(name + suffix) if mode == MODES[
        2
    ] and exists else None


def registered_fonts() -> dict[int, tuple[str, Any]]:
    """Read registered packages without activating or completing any source font."""

    workspace = fl.flWorkspace.instance()
    return {
        int(f.id): (str(f.path) or f"Font {f.id}", package)
        for f in fl.AllFonts()
        if (package := workspace.findPackageId(int(f.id))) is not None
        and not package.isNull
    }


def resolve(source_id: int, destination_id: int) -> tuple[Any, Any]:
    """Require two registered fonts, equal units per em and the current destination."""

    fonts, current = registered_fonts(), scripting.current_package()
    if (
        source_id == destination_id
        or source_id not in fonts
        or destination_id not in fonts
        or current is None
        or current.id != fonts[destination_id][1].id
    ):
        raise ValueError(
            "Keep both fonts open and the destination current; choose another source."
        )
    source, destination = fonts[source_id][1], fonts[destination_id][1]
    if float(source.info.unitsPerEm) != float(destination.info.unitsPerEm):
        raise ValueError("Source and destination units per em must match.")
    return source, destination


def layer_data(layer: Any, deadline: float) -> dict[str, Any]:
    """Snapshot each nodes() once; never use Python wrapper identity as a key."""
    shapes = []
    for shape in layer.shapes:
        contours = []
        for contour in shape.contours:
            nodes = tuple(
                (
                    float(n.x),
                    float(n.y),
                    bool(n.isOn()),
                    int(n.nodeState) & ~0x20,
                    str(n.name),
                )
                for n in contour.nodes()
            )
            if monotonic() >= deadline:
                raise TimeoutError("Layer capture expired; select fewer glyphs.")
            contours.append(
                (bool(contour.closed), bool(contour.isTT), str(contour.name), nodes)
            )
        tx = shape.transform
        matrix = tuple(
            float(getattr(tx, f"m{i}{j}")()) for i in (1, 2, 3) for j in (1, 2, 3)
        )
        shapes.append(
            (
                str(shape.name),
                str(shape.shapeData.name),
                str(shape.shapeData.note),
                matrix,
                tuple(contours),
            )
        )
    pins = tuple(
        sorted(
            (str(a.name), float(a.point.x()), float(a.point.y()))
            for a in mask_api.own_anchors(layer)
        )
    )
    values = [
        float(layer.advanceWidth),
        *(v for p in pins for v in p[1:]),
        *(v for s in shapes for c in s[4] for n in c[3] for v in n[:2]),
    ]
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Layer coordinates and advance must be finite.")
    return {"width": values[0], "shapes": tuple(shapes), "anchors": pins}


def matches(layer: Any, data: dict[str, Any]) -> bool:
    """Compare a layer with a snapshot; an embedded mask holds only shapes."""
    found = layer_data(layer, monotonic() + 3)
    if mask_api.is_view(layer):
        return found["shapes"] == data["shapes"]
    return found == data


def mask_target(glyph: Any, body: Any, name: str) -> Any | None:
    """Return the mask to write: shown, else named ``name``, else a new embedded one.

    Only FontLab 9.2 or later gives the last; asking for it changes nothing
    until a shape is added. None means that a separate mask must be created.
    """
    mask = mask_api.find(body)
    if mask is None:
        mask = glyph.findLayer(name)
    if (mask is None or mask.isNull) and mask_api.embeds(body):
        mask = body.getMaskLayer(True)
    return None if mask is None or mask.isNull else mask


def usable(layer: Any, *, source: bool) -> None:
    """Refuse content the copy cannot preserve, rather than silently dropping it."""
    if layer is None or layer.isNull:
        raise ValueError("layer is missing")
    if mask_api.is_view(layer):  # its body was checked; the rest is the body's
        if any(s.isComponent for s in layer.shapes):
            raise ValueError("components are not transferred")
        return
    if layer.autoLayer or layer.isLocked or layer.isService:
        raise ValueError("automatic, locked or service layer")
    if layer.hasHints or layer.hasTTH or layer.guidelines:
        raise ValueError("hints or guides are not transferred")
    if any(
        str(getattr(layer, n)) for n in ("metricsLeft", "metricsRight", "metricsWidth")
    ):
        raise ValueError("metric expressions are not transferred")
    if any(s.isComponent for s in layer.shapes):
        raise ValueError("components are not transferred")
    if source:
        for shape in layer.shapes:
            for contour in shape.contours:
                if contour.getProperties() or any(
                    n.getProperties() or n.getProperty("corner_smooth") is not None
                    for n in contour.nodes()
                ):
                    raise ValueError("custom node or contour properties")
    names = [str(a.name) for a in layer.anchors]
    if len(names) != len(set(names)):
        raise ValueError("repeated anchor names")


def survey(
    source: Any,
    destination: Any,
    names: list[str],
    mappings: list[tuple[str, str]],
    mode: str,
    suffix: str,
    facts: Any,
) -> list[dict[str, Any]]:
    """Keep every refused glyph/layer row; plan only the selected destination names."""

    if not names or not mappings:
        raise ValueError("Select destination glyphs and add mappings.")
    if len({right.casefold() for _, right in mappings}) != len(mappings):
        raise ValueError("Map each destination once.")
    deadline, rows = monotonic() + 3 + len(names) * len(mappings), []
    for name in names:
        a, b = (
            (source.findName(name), destination.findName(name))
            if monotonic() < deadline
            else (None, None)
        )
        for left, right in mappings:
            row = {
                "name": name,
                "source": left,
                "target": right,
                "backup": None,
                "mode": mode,
                "note": "",
                "data": None,
                "before": None,
                "mask_name": "mask." + right if mode == "Mask" else None,
            }
            try:
                if monotonic() >= deadline:
                    raise TimeoutError("Layer capture expired; select fewer glyphs.")
                if not left.strip():
                    raise ValueError("enter a source layer name")
                if a is None or a.isNull or b is None or b.isNull:
                    raise ValueError("glyph missing in source or destination")
                reason = history.refusal(facts, name, "geometry")
                if reason:
                    raise ValueError(reason)
                src, body = a.findLayer(left), b.findLayer(right)
                usable(src, source=True)
                exists = body is not None and not body.isNull
                target, backup = collision(right, suffix, mode, exists)
                row.update(target=target, backup=backup)
                if mode == "Mask":
                    if not exists or body.autoLayer or body.isLocked or body.isService:
                        raise ValueError("missing, automatic, locked or service body")
                    resolved = mask_api.find(body)
                    if (
                        resolved is not None
                        and not mask_api.is_view(resolved)
                        and str(resolved.name) != row["mask_name"]
                    ):
                        raise ValueError("mask belongs to another layer")
                    dst = (
                        b.findLayer(row["mask_name"]) if resolved is None else resolved
                    )
                else:
                    dst = b.findLayer(target)
                if dst is not None and not dst.isNull:
                    usable(dst, source=False)
                if backup is not None and (
                    body.isMasterLayer
                    or backup.casefold()
                    in {str(m).casefold() for m in destination.masters}
                    or any(
                        str(x.name).casefold() == backup.casefold() for x in b.layers
                    )
                ):
                    raise ValueError(
                        "cannot rename a master or replace an existing backup"
                    )
                if mode == MODES[1] and dst is not None and not dst.isNull:
                    raise ValueError("suffixed layer already exists")
                if (
                    (dst is None or dst.isNull)
                    and mode != "Mask"
                    and any(
                        str(x.name).casefold() == target.casefold() for x in b.layers
                    )
                ):
                    raise ValueError("a case-insensitive target name already exists")
                if (
                    (dst is None or dst.isNull)
                    and mode != "Mask"
                    and target.casefold()
                    in {str(m).casefold() for m in destination.masters}
                ):
                    raise ValueError("destination master layer is missing")
                row["data"] = layer_data(src, deadline)
                row["before"] = (
                    layer_data(dst, deadline)
                    if dst is not None and not dst.isNull
                    else None
                )
                if (
                    dst is not None
                    and not dst.isNull
                    and backup is None
                    and not mask_api.is_view(dst)
                ):
                    old = anchors.anchor_points(dst)
                    if any(
                        (x, y) == (0, 0) and old.get(n, (x, y)) != (x, y)
                        for n, x, y in row["data"]["anchors"]
                    ):
                        raise ValueError(
                            "existing anchor would move to origin (fl#8527)"
                        )
            except (ValueError, RuntimeError) as error:
                row["note"] = str(error)
            rows.append(row)
    return rows


def make_plan(
    source_id: int,
    destination_id: int,
    names: list[str],
    mappings: list[tuple[str, str]],
    mode: str,
    suffix: str,
) -> dict[str, Any]:
    """Run one destination dependency scan per explicit Preview."""

    source, destination = resolve(source_id, destination_id)
    facts = history.scan_auto_facts(destination)
    return {
        "source_id": source_id,
        "destination_id": destination_id,
        "names": list(names),
        "mappings": mappings,
        "mode": mode,
        "suffix": suffix,
        "rows": survey(source, destination, names, mappings, mode, suffix, facts),
    }


def clone_shapes(layer: Any) -> list[Any]:
    """Restore clone losses through contour_copy before history starts."""

    output = []
    for old in layer.shapes:
        new = old.clone()
        new.name, new.shapeData.name, new.shapeData.note = (
            old.name,
            old.shapeData.name,
            old.shapeData.note,
        )
        new.transform, new.selected, new.active = old.transform, False, False
        for before, after in zip(old.contours, new.contours, strict=True):
            after.name = before.name
            copies.repair_nodes(before, after)
            if before.isTT != after.isTT or before.closed != after.closed:
                raise ValueError("Native clone changed contour topology.")
        output.append(new)
    return output


def apply_plan(
    tool: Any, plan: dict[str, Any], confirmed: bool, title: str = TITLE
) -> dict[str, Any]:
    """Recheck the visible plan and write one destination Undo step (the original's, through ``AppShell.history``)."""

    if not confirmed:
        raise ValueError("Preview and confirm the destination changes.")
    source, destination = resolve(plan["source_id"], plan["destination_id"])
    facts = history.scan_auto_facts(destination)
    rows = survey(
        source,
        destination,
        plan["names"],
        plan["mappings"],
        plan["mode"],
        plan["suffix"],
        facts,
    )
    if rows != plan["rows"]:
        raise ValueError("Source or destination changed; Preview again.")
    prepared, existing, owners, retain = [], [], {}, []
    for row in rows:
        if row["note"]:
            continue
        glyph = destination.findName(row["name"])
        body = glyph.findLayer(row["target"])
        target = (
            mask_target(glyph, body, row["mask_name"])
            if row["mode"] == "Mask"
            else body
        )
        if target is not None and target.isNull:
            target = None
        if row["backup"]:
            existing.append(body)
            target = None
        if target is not None:
            existing.append(mask_api.owner(target))
            retain.extend(
                obj for s in target.shapes for obj in history.component_history(s)
            )
        if row["mode"] == "Mask" and target is None:
            existing.append(body)
        stage = target if target is not None else fl.flLayer()
        if target is None:
            stage.name = checked_name(row["target"])
        wanted = {n: (x, y) for n, x, y in row["data"]["anchors"]}
        if mask_api.is_view(stage):  # it shows its body's anchors: keep them all
            wanted = {n: tuple(p) for n, p in anchors.anchor_points(stage).items()}
        edits = [
            ("remove", n, None) for n in anchors.anchor_points(stage) if n not in wanted
        ]
        old_points = anchors.anchor_points(stage)
        edits += [("set", n, p) for n, p in wanted.items() if old_points.get(n) != p]
        anchors.require_safe([(glyph, stage, edits)], facts)
        steps = anchors.prepare(stage, edits)
        retain.extend(pin for action, pin, _ in steps if action == "remove")
        shapes = clone_shapes(source.findName(row["name"]).findLayer(row["source"]))
        prepared.append((row, glyph, body, target, stage, steps, shapes))
        owners[row["name"]] = glyph
    if not prepared:
        return {
            "pending_updates": (),
            "pending_note": "",
            "changed": 0,
            "kept": len(rows),
        }
    made, failures = [], []

    def mutate() -> list[Any]:
        for row, glyph, body, target, stage, steps, shapes in prepared:
            try:
                if row["backup"]:
                    body.name = row["backup"]
                if target is None:
                    try:
                        if row["mode"] == "Mask":
                            body.getMaskLayer(True)
                        else:
                            glyph.addLayer(stage)
                    finally:
                        target = (
                            glyph.findLayer(row["mask_name"])
                            if row["mode"] == "Mask"
                            else glyph.findLayer(row["target"])
                        )
                        if target is not None and not target.isNull:
                            made.append(target)
                    if target is None or target.isNull:
                        raise RuntimeError("FontLab did not attach the target layer.")
                for shape in list(target.shapes):
                    target.removeShape(shape)
                for shape in shapes:
                    target.addShape(shape)
                if not mask_api.is_view(target):  # these would change the body
                    anchors.write(target, steps)
                    target.advanceWidth = row["data"]["width"]
                writer.settle(mask_api.owner(target))
            except Exception as error:  # noqa: BLE001 - finish history for every attached object
                failures.append(error)
                break
        return made

    def read_back() -> list[str]:
        if failures:
            raise RuntimeError(str(failures[0])) from failures[0]
        missed = []
        for row, glyph, body, _, _, _, _ in prepared:
            target = (
                mask_target(glyph, body, row["mask_name"])
                if row["mode"] == "Mask"
                else glyph.findLayer(row["target"])
            )
            if target is None or target.isNull or not matches(target, row["data"]):
                missed.append(row["name"] + "/" + row["target"])
            if row["backup"]:
                backup = glyph.findLayer(row["backup"])
                if (
                    backup is None
                    or backup.isNull
                    or layer_data(backup, monotonic() + 3) != row["before"]
                ):
                    missed.append("backup differs: " + row["name"])
            original = source.findName(row["name"]).findLayer(row["source"])
            if layer_data(original, monotonic() + 3) != row["data"]:
                missed.append("source changed: " + row["name"])
        return missed

    done = commit(
        tool,
        title,
        existing,
        list(owners.values()),
        mutate,
        retain=retain,
        read_back=read_back,
        window=int(destination.id),
    )
    if done is None:
        raise RuntimeError(refusal_text(tool))
    if done.mismatches:
        raise RuntimeError(
            "Native changes may remain; use Edit > Undo. " + "; ".join(done.mismatches)
        )
    return {
        "pending_note": done.pending_note,
        "pending_updates": done.pending_updates,
        "changed": len(prepared),
        "kept": sum(bool(r["note"]) for r in rows),
    }


class FromFontPanel(Panel):
    """The original mapping editor as a tab mode; Preview rows are a GlyphTable."""

    def __init__(self, tool: Tool) -> None:
        super().__init__(tool)
        gui = Qt.QtGui
        self.plan_data: Any = None
        self.names: list[str] = []
        self.source_ids: list[int] = []
        self.destination_id: int | None = None
        self.source_picker = combo(self.widget, [], self.invalidate)
        form_row(
            self.widget,
            self.page.inputs,
            "Source font",
            self.source_picker,
            "Copies layers from this open font into the current font. Both fonts need the same units per em.",
        )
        options = gui.QHBoxLayout()
        self.layout.addLayout(options)
        self.mode_picker = combo(self.widget, list(MODES), self.invalidate)
        form_row(
            self.widget,
            options,
            "If a layer exists",
            self.mode_picker,
            "Chooses whether to overwrite the destination layer, keep a suffixed copy, or put the incoming content in its mask.",
        )
        self.suffix_field = line_edit(self.widget, ".copy", "", self.invalidate)
        form_row(
            self.widget,
            options,
            "Suffix",
            self.suffix_field,
            "Added to the incoming or destination layer name in either suffix mode. It is ignored for Overwrite and Mask.",
        )
        self.mapping_table = gui.QTableWidget(1, 2, self.widget)
        self.mapping_table.setHorizontalHeaderLabels(
            ["Source layer", "Destination layer"]
        )
        self.mapping_table.cellChanged.connect(lambda *args: self.invalidate())
        self.layout.addWidget(self.mapping_table)
        set_help(
            self.mapping_table,
            "Layer mapping",
            "Each row maps one source layer name to one destination layer name. Add rows when the fonts use different master names.",
        )
        self.grid = self.table(
            ["Glyph", "Source layer", "Destination layer", "Action"], self.row_chosen
        )
        self.confirm_box = gui.QCheckBox("Confirm destination changes", self.widget)
        self.layout.addWidget(self.confirm_box)
        set_help(
            self.confirm_box,
            "Confirm destination changes",
            "Allows Copy to change the destination layers shown in the preview. Changing a mapping clears this confirmation.",
        )
        self.status = bar_text(self)
        self.status.setText(
            "Select glyphs in the destination Font window, then press Use selection."
        )
        line = gui.QHBoxLayout()
        self.page.inputs.addLayout(line)
        button(
            self.widget,
            line,
            "Use selection",
            self.guarded(self.reload_selection),
            "Reads the glyphs selected in the destination Font window and refreshes the list of other open source fonts.",
        )
        line.addStretch()
        self.page.inputs.addStretch(1)
        mappings = gui.QHBoxLayout()
        self.layout.insertLayout(self.layout.indexOf(self.confirm_box), mappings)
        button(
            self.widget,
            mappings,
            "Add mapping",
            self.guarded(self.add_mapping),
            "Adds another source-layer and destination-layer name pair to the mapping table.",
        )
        mappings.addStretch()
        unused = gui.QHBoxLayout()  # the bar takes these two buttons
        preview = button(
            self.widget,
            unused,
            "Preview",
            self.guarded(self.preview_copy),
            "Lists the destination layers that would be copied or kept. The fonts stay unchanged.",
        )
        copy = button(
            self.widget,
            unused,
            "Copy",
            self.guarded(self.copy_rows),
            "Copies the previewed layers into the selected glyphs of the destination font as one Undo step.",
        )
        bar_actions(self, preview, copy)
        self.guarded(self.reload_selection)()

    def guarded(self, action: Any) -> Any:
        """Show a refusal on this mode's status line (the original's guarded slots)."""

        def slot(*args: Any) -> None:
            try:
                action()
            except (ValueError, RuntimeError, TimeoutError) as error:
                self.status.setText(user_text(error))

        return slot

    def refresh(self) -> None:
        """A shell reload keeps the mapping; Copy re-surveys both fonts anyway."""

    def invalidate(self) -> None:
        self.plan_data = None
        self.confirm_box.setChecked(False)
        self.grid.set_rows([])

    def reload_selection(self) -> None:
        package = scripting.current_package()
        if package is None:
            raise ValueError("Open a destination font first.")
        guards.require_selection_window(int(package.id))
        fonts = registered_fonts()
        destination_id = next(
            (key for key, (_, item) in fonts.items() if item.id == package.id), None
        )
        if destination_id is None:
            raise ValueError("Open a registered destination font first.")
        names = font_selection(package, monotonic() + 3)
        source_fonts = [
            (identity, label)
            for identity, (label, _) in fonts.items()
            if identity != destination_id
        ]
        master = str(package.master)
        self.invalidate()
        self.source_picker.clear()
        for identity, label in source_fonts:
            self.source_picker.addItem(f"{label} [{identity}]")
        gui = Qt.QtGui
        self.mapping_table.setItem(0, 0, gui.QTableWidgetItem(master))
        self.mapping_table.setItem(0, 1, gui.QTableWidgetItem(master))
        self.invalidate()
        self.destination_id, self.names = destination_id, list(names)
        self.source_ids = [identity for identity, _ in source_fonts]
        self.subtitle.setText(f"{len(self.names)} destination glyphs")
        self.status.setText(
            f"{len(self.names)} destination glyphs selected. Edit the mapping names."
            if self.names
            else "Select glyphs in the destination Font window, then press Use selection."
        )

    def add_mapping(self) -> None:
        self.invalidate()
        self.mapping_table.setRowCount(get(self.mapping_table.rowCount) + 1)

    def preview_copy(self) -> None:
        self.invalidate()
        index = get(self.source_picker.currentIndex)
        if not 0 <= index < len(self.source_ids):
            raise ValueError("Choose another open source font.")
        mappings = []
        for number in range(get(self.mapping_table.rowCount)):
            items = [self.mapping_table.item(number, col) for col in (0, 1)]
            if any(item is None for item in items):
                raise ValueError("Fill both layer names in every mapping row.")
            mappings.append(tuple(str(get(item.text)) for item in items))
        if self.destination_id is None:
            raise ValueError("Open a destination font first.")
        plan = make_plan(
            self.source_ids[index],
            self.destination_id,
            self.names,
            mappings,
            str(get(self.mode_picker.currentText)),
            str(get(self.suffix_field.text)),
        )
        self.grid.set_rows([
            (r["name"], r["mask_name"] or r["target"],
             (r["source"], r["mask_name"] or r["target"], "Kept: " + r["note"] if r["note"] else "Copy"))
            for r in plan["rows"]
        ])  # fmt: skip
        self.plan_data = plan
        kept = sum(bool(r["note"]) for r in plan["rows"])
        self.status.setText(
            f"{len(plan['rows']) - kept} layers to copy · {kept} kept. Confirm, then Copy."
        )

    def copy_rows(self) -> None:
        if self.plan_data is None:
            raise ValueError("Preview first.")
        require_visible(self.grid)
        try:
            names = [r["name"] for r in self.plan_data["rows"] if not r["note"]]
            result = apply_plan(self.tool, self.plan_data, bool(self.confirm_box.isChecked()),
                                undo_label("copy layers from font", names))  # fmt: skip
            text = f"Copied {plural(result['changed'], 'layer')}; kept {result['kept']}. One Undo step." + (
                " · " + result["pending_note"] if result.get("pending_note") else "")  # fmt: skip
            self.status.setText(text)
            self.tool.say(text)
        finally:
            self.plan_data = None
            self.confirm_box.setChecked(False)

    def row_chosen(self, name: str, layer: Any) -> None:
        if self.tool.preview is not None and name:
            self.tool.preview.load(name, layer or None)


__all__ = ["KEY", "MODES", "TITLE", "FromFontPanel", "apply_plan", "checked_name", "clone_shapes", "collision",
           "layer_data", "make_plan", "registered_fonts", "resolve", "survey", "usable"]  # fmt: skip
