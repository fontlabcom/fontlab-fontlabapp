# this_file: src/fontlabapp/fontui/outline_editing.py
# SPDX-License-Identifier: Apache-2.0
"""Named outline/curve task tabs over the existing Doctor and native strategies."""

from importlib import import_module
from typing import Any

import fontlabapp.fontui as fontui  # noqa: PLR0402 - native package lookup
from fontlabapp.core import linked_metrics as links
from fontlabapp.core.scripting import _native_id, _selection_action, current_package
from fontlabapp.masters.layers import selection as layer_selection
from fontlabapp.qt.help import set_help
from fontlabapp.qt.widgets import _cleanup_failure
from fontlabapp.studios import TabSpec
from fontlabapp.studios.outline_doctor.checks import by_key
from fontlabapp.studios.outline_doctor.model import Check, Issue, Option, after
from fontlabapp.studios.outline_doctor.session import Doctor
from fontlabapp.studios.outline_doctor.tabs import (
    CHECK_HELP,
    FixTab,
    _edit_count,
)
from fontlabapp.studios.transform_studio.native import snapshot

from .outline_group import discard_button, group
from . import outline_order as order
from . import outline_simplify as simplify

OUTLINE = (
    "add_extremes",
    "correct_direction",
    "delete_close_points",
    "delete_duplicate_contours",
    "delete_small_contours",
    "fix_zero_handles",
    "optimize_start_points",
    "remove_overlap",
    "round_coordinates",
)
STALE_NOTE = "The glyphs, masters or settings changed. Preview again."
CURVES = (
    "curve_all_straights",
    "straighten_all_curves",
    "straighten_short_curves",
    "retract_handles",
    "simplify_selected_nodes",
)


def _after_edits(key: str, layer: Any, edits: list) -> tuple:
    """Supply the Doctor ghost from the native edits for linked outline previews."""
    moves, deleted, removed, ends = {}, set(), {}, set()
    for edit in edits:
        if key == "round_coordinates" and edit[0] == "nodes":
            moves.update((_native_id(n), (x, y)) for n, x, y in edit[1])
        elif key == "retract_handles":
            moves.update((_native_id(n), (x, y)) for n, x, y in edit)
        elif key == "delete_small_contours":
            deleted.add(_native_id(edit[1]))
        elif key in ("delete_close_points", "simplify_selected_nodes"):
            removed[_native_id(edit[0])] = set(edit[1])
        elif key in (
            "straighten_all_curves",
            "straighten_short_curves",
            "fix_zero_handles",
        ):
            ends.update(_native_id(n) for n in edit[1])
            if key == "fix_zero_handles":
                moves.update((_native_id(n), (x, y)) for n, x, y in edit[2])
    if not (moves or deleted or removed or ends):
        return ()
    changes = []
    for si, shape in enumerate(layer.shapes):
        if shape.isComponent:
            continue
        for ci, contour in enumerate(shape.contours):
            contour_id = _native_id(contour)
            if contour_id in deleted:
                changes.extend(after(si, ci, None, shape))
                continue
            nodes = list(contour.nodes())
            skip = removed.get(contour_id, set())
            ids = [_native_id(n) for n in nodes]
            for i, node_id in enumerate(ids):
                if node_id in ends:
                    skip.update(((i - 1) % len(nodes), (i - 2) % len(nodes)))
            if skip or any(node_id in moves for node_id in ids):
                points = [
                    (*moves.get(ids[i], (n.x, n.y)), n.isOn())
                    for i, n in enumerate(nodes)
                    if i not in skip
                ]
                changes.extend(after(si, ci, points, shape))
    return tuple(changes)


def native_check(
    key: str,
    title: str,
    planner: Any,
    editor: Any,
    *,
    structural: bool = False,
    options: tuple = (),
) -> Check:
    """Adapt existing plans without changing their edits, compatibility keys or advice."""

    def plan(layer: Any, values: dict, context: Any) -> list[Issue]:
        changes = planner(layer, values, context)
        edits = [row.edit for row in changes if row.edit is not None]
        prepared = editor.prepare(layer, edits)
        if len(prepared) != len(edits):
            raise ValueError("Prepared outline edits no longer match the preview rows.")
        prepared = iter(prepared)
        issues = [
            Issue(
                row.name,
                row.old,
                row.new,
                next(prepared) if row.edit is not None else None,
                row.problem,
                row.key,
            )
            for row in changes
        ]
        if edits and links.formulas(layer):
            issues[0] = issues[0]._replace(after=_after_edits(key, layer, edits))
        return issues

    return Check(
        key,
        title,
        title,
        title.lower(),
        title + ".py",
        plan,
        lambda layer, edits, values: editor.write(layer, edits),
        lambda layer, edits: editor.check([(layer, edits)]),
        structural=structural,
        scope="all",
        options=options,
        bases=True,
        advise=lambda layer, edits: getattr(editor, "advice", ()),
        readback_tolerance=getattr(editor, "readback_tolerance", 0.01),
    )


def checks(title: str) -> tuple[Check, ...]:
    if title not in ("Outline Doctor", "Curve Editor"):
        raise ValueError("Choose Outline Doctor or Curve Editor.")
    extra = {
        "correct_direction": native_check(
            "correct_direction",
            "Correct Contour Direction",
            lambda layer, values, context: order.direction_changes(layer),
            order.ReverseEditor(),
        ),
        "optimize_start_points": native_check(
            "optimize_start_points",
            "Optimize Start Points",
            lambda layer, values, context: order.start_changes(
                layer, context.reference if values["match"] else None
            ),
            order.StartEditor(),
            structural=True,
            options=(
                Option(
                    "match",
                    "Match preview master",
                    "tick",
                    True,
                ),
            ),
        ),
        "simplify_selected_nodes": native_check(
            "simplify_selected_nodes",
            "Simplify Selected Nodes",
            lambda layer, values, context: simplify.changes(layer, context.reference),
            simplify.SimplifyEditor(),
            structural=True,
        ),
    }

    def migrated(key: str) -> Check:
        if key in extra:
            return extra[key]
        base = by_key(key)
        module = import_module("fontlabapp.fontui.outline_routes." + key)
        strategies = {
            "add_extremes": (
                lambda layer, values, context: module.extreme_changes(layer),
                "ExtremesEditor",
            ),
            "delete_close_points": (
                lambda layer, values, context: module.changes(
                    layer, values["distance"]
                ),
                "MergeEditor",
            ),
            "delete_duplicate_contours": (
                lambda layer, values, context: module.duplicate_changes(
                    layer, values["tolerance"]
                ),
                "RemoveEditor",
            ),
            "delete_small_contours": (
                lambda layer, values, context: module.small_changes(
                    layer, values["threshold"]
                ),
                "RemoveEditor",
            ),
            "fix_zero_handles": (
                lambda layer, values, context: module.zero_changes(
                    layer, values["pull"]
                ),
                "HandleEditor",
            ),
            "remove_overlap": (
                lambda layer, values, context: module.overlap_changes(layer, {}),
                "MergeEditor",
            ),
            "round_coordinates": (
                lambda layer, values, context: module.round_changes(
                    layer, int(values["grid"]), values["offsets"], values["anchors"]
                ),
                "RoundEditor",
            ),
            "straighten_short_curves": (
                lambda layer, values, context: module.straighten_changes(
                    layer, values["chord"], values["handles"]
                ),
                "LineEditor",
            ),
            "retract_handles": (
                lambda layer, values, context: module.changes(
                    layer, values["selected"], context.reference
                ),
                "RetractEditor",
            ),
            "curve_all_straights": (
                lambda layer, values, context: _conversion(module, layer, context),
                "ConversionEditor",
            ),
            "straighten_all_curves": (
                lambda layer, values, context: _conversion(module, layer, context),
                "ConversionEditor",
            ),
        }
        planner, editor = strategies[key]
        return native_check(
            key,
            base.title,
            planner,
            getattr(module, editor)(),
            structural=base.structural,
            options=base.options,
        )._replace(scope=base.scope)

    return tuple(
        migrated(key) for key in (OUTLINE if title == "Outline Doctor" else CURVES)
    )


def _conversion(module: Any, layer: Any, context: Any) -> list:
    selected = layer_selection._outline_selection()
    reference = next(
        (o for o in selected.occurrences if o.glyph_name == context.glyph), None
    )
    if reference is None:
        return [module.writer.Change("glyph", "", "no current selected layer, kept")]
    layer_selection._require_foreground((reference,))
    return module.changes(layer, reference.layer)


class OperationTab(FixTab):
    """One stable task identity with a reviewed source snapshot and original options."""

    REMOVE_HINTS = False  # Hint Tools removes them

    def __init__(self, studio: Doctor, check: Check):
        self.operation_check, self.accepted, self._staged_text = check, None, None
        super().__init__(studio)
        set_help(
            self.table.view,
            "Changes",
            CHECK_HELP[check.key] + " Choose a row to see its glyph and master.",
        )
        self._watch()

    def _watch(self) -> None:
        """Every input that belongs to the accepted preview updates the bar."""
        ticks = [self.all_masters, self.compatible, self.allow_bases, self.allow_hinted]
        boxes = self.inputs[self.check().key]
        for option in self.check().options:
            if option.kind == "tick":
                ticks.append(boxes[option.key])
            else:
                boxes[option.key].valueChanged.connect(lambda *args: self.inputs_changed())
        for tick in ticks:
            tick.toggled.connect(lambda *args: self.inputs_changed())
        self.glyphs_field.textChanged.connect(lambda *args: self.inputs_changed())

    def inputs_changed(self) -> None:
        """Say why Apply went off, and take that back when the inputs match again."""
        if self.accepted is None:
            return
        try:
            ready = self._inputs_ready()
        except Exception as error:  # noqa: BLE001 - the font may be gone
            self.studio.say(str(error))
            return
        if ready and self._staged_text is not None:
            text, self._staged_text = self._staged_text, None
            self.studio.say(text)
        elif not ready and self.targets.valid and self._staged_text is None:
            self._staged_text = self.studio.status
            self.studio.say(STALE_NOTE)

    def _master_changed(self) -> None:
        super()._master_changed()
        self.inputs_changed()

    def bind_actions(self, page: Any) -> None:
        """Bind the bar for this action; ``page`` is its tab. Discard is one button for all."""
        shell = self.studio.shell
        discard = discard_button(shell)
        shell.task_of_page[page] = self
        shell.action_bar.removeWidget(discard)  # binding again must not move it
        shell.set_actions(
            page,
            refresh=self.studio.reload,
            preview=self.preview_changes,
            apply=self.apply_changes,
            ready=self._inputs_ready,
            dirty=lambda: self.accepted is not None,
            more=(discard,),
        )

    def show_help(self) -> None:
        """All actions of this window share the help that ``show`` gives the bar."""

    def use_selection(self) -> list[str]:
        try:
            self.studio.package()
            return super().use_selection()
        except Exception as error:  # noqa: BLE001 - contain native Qt callback failures
            self.studio.say(str(error))
            return []

    def row_chosen(self, name: str, layer: Any = None) -> None:
        try:
            self.studio.package()
            super().row_chosen(name, layer)
            self.inputs_changed()
        except Exception as error:  # noqa: BLE001 - contain native Qt callback failures
            self.studio.say(f"Preview unavailable: {error}")

    def remove_hints(self) -> int:
        self.studio.say("Use Hint Tools to remove PostScript hints.")
        return 0

    def check(self) -> Check:
        return self.operation_check

    def controls(self) -> None:
        check = self.check()
        self.compatible.setVisible(check.structural)
        self.all_masters.setChecked(check.scope == "all")
        self.allow_bases.setVisible(check.bases)
        self.inputs = {check.key: {}}
        if check.options:
            options = self.line()
            for index, option in enumerate(check.options):
                if index and option.kind == "spin":
                    options.addSpacing(8)  # Separate adjacent label/field pairs.
                self.inputs[check.key][option.key] = self.option(options, option)

    def discard(self) -> None:
        self.accepted = self.reviewed = self._staged_text = None
        self.show_rows([])
        if self.studio.preview is not None:
            self.studio.preview.set_overlay(None)
        self.studio.say("Preview cleared. The font is unchanged.")

    def _inputs(self) -> tuple:
        self.studio.package()
        return tuple(self.names()), self.studio.master, self.options(), self._kwargs()

    def _inputs_ready(self) -> bool:
        """Footer updates only need inputs. Apply checks the live drawing once."""
        return (
            self.targets.valid
            and self.accepted is not None
            and self.accepted[:4] == self._inputs()
        )

    def signature(self) -> tuple:
        """Include lock and automatic flags so a changed target needs a new preview."""
        studio = self.studio
        inputs = self._inputs()
        names, _, _, options = inputs
        compatible = self.check().structural and options["compatible"]
        masters = studio.targets(options["all_masters"] or compatible)
        facts = []
        for name in names:
            for master in masters:
                layer = studio.layer(name, master)
                if layer is None:
                    facts.append((name, master, None))
                    continue
                facts.append(
                    (
                        name,
                        master,
                        snapshot(layer),
                        bool(fontui.layer_is_hinted(layer)),
                        bool(layer.autoLayer),
                        tuple(
                            (
                                getattr(shape, "note", ""),
                                tuple(
                                    tuple(
                                        getattr(node, "nodeState", None)
                                        for node in contour.nodes()
                                    )
                                    for contour in shape.contours
                                ),
                            )
                            for shape in layer.shapes
                        ),
                    )
                )
        selected = None
        if self.check().key in ("curve_all_straights", "straighten_all_curves"):
            source = layer_selection._outline_selection()
            chosen = set(names)
            rows = tuple(o for o in source.occurrences if o.glyph_name in chosen)
            layer_selection._require_foreground(rows)
            selected = (
                getattr(source, "context", source),
                tuple((o, snapshot(o.layer)) for o in rows),
            )
        return (*inputs, selected, tuple(facts))

    @_selection_action()
    def preview_changes(self) -> list:
        self.accepted = self._staged_text = None
        before = self.signature()
        rows = self.preview_fix()
        if before != self.signature():
            raise ValueError(
                "Source changed during preview; refresh and preview again."
            )
        if _edit_count(rows):
            self.accepted = before
        return rows

    def ready(self) -> bool:
        return (
            self.targets.valid
            and self.accepted is not None
            and self.accepted == self.signature()
        )

    @_selection_action()
    def apply_changes(self) -> bool:
        try:
            if not self.ready():
                message = "Preview Changes first; inputs or source changed."
                if (
                    self.check().key == "round_coordinates"
                    and self.accepted is not None
                ):
                    self.studio.say(message)
                    return False
                raise ValueError(message)
            return self.apply_fix()
        finally:
            self.accepted = self._staged_text = None


@_selection_action()
def show(
    title: str = "Outline Doctor",
    parent: Any = None,
    *,
    package: Any = None,
    font: Any = None,
    preview: Any = None,
) -> Any:
    """Open one captured font; preserve per-task staged plans when switching tabs."""
    operations = checks(title)
    empty = fontui._no_font_window(title, package or current_package, parent)
    if empty is not None:
        return empty
    shell = fontui.app_shell(title, "tglyph", parent=parent, package=package)
    try:
        captured_package = shell.package()
        captured_font = (font or fontui.current_font)()
        if captured_package is None or captured_font is None:
            raise ValueError("Open a font first.")
        supplier = package or current_package

        def bound_package() -> Any:
            current = supplier()
            if current is None or _native_id(current) != _native_id(captured_package):
                raise ValueError(
                    "Active font changed; reopen the outline tool for that font."
                )
            return captured_package

        shell._package = bound_package
        studio = shell.outline_doctor = Doctor(shell, font=lambda: captured_font)
        studio.APP = title
        studio.reload()
        studio.preview = (preview or _preview)(shell, studio)
        if studio.preview is not None:
            shell.set_preview(studio.preview)
        shell.operation_tabs = [OperationTab(studio, check) for check in operations]
        if title == "Outline Doctor":
            tasks = {tab.check().key: tab for tab in shell.operation_tabs}
            for label, keys in (
                ("Nodes", ("add_extremes", "delete_close_points", "round_coordinates")),
                ("Contours", ("correct_direction", "optimize_start_points")),
                (
                    "Clean up",
                    (
                        "delete_duplicate_contours",
                        "delete_small_contours",
                        "remove_overlap",
                    ),
                ),
            ):
                choices = [(tasks[key].check().title, tasks[key]) for key in keys]
                page = group(
                    shell,
                    choices,
                    "Choose a fix for the listed glyphs. Each action keeps its own settings and preview.",
                )
                shell.add_tab(TabSpec(label, lambda owner, page=page: page))
            singles = [("Zero handles", tasks["fix_zero_handles"])]
        else:
            singles = zip(
                ("To curves", "To lines", "Short curves", "Retract", "Simplify"),
                shell.operation_tabs,
                strict=True,
            )
        for label, tab in singles:
            shell.add_tab(TabSpec(label, lambda owner, tab=tab: tab.widget))
            tab.bind_actions(tab.widget)
        studio.reload()
        set_help(
            shell.refresh_button,
            "Refresh",
            "Reads the masters again. Choose Use font selection to replace the glyph names.",
        )
        set_help(
            shell.preview_button,
            "Preview Changes",
            "Skips locked layers and glyphs with automatic layers. Compatibility checks skip the whole glyph if a master is unavailable.",
        )
        set_help(
            shell.apply_button,
            "Apply Changes",
            "Applies the previewed fix to the named glyphs in one Undo step. Preview again if the glyphs or settings change.",
        )
        shell.set_about(
            "FontLab App contributors (Apache-2.0). Independent adaptations after Simon Cozens "
            "(MIT) and Pedro Arilla (Apache-2.0).\n"
            "Sources: github.com/fontlabcom/fontlab-python-scriptmix, "
            "github.com/simoncozens/GlyphsScripts, github.com/pedroarilla/glyphs-scripts.\n"
            "See Scriptmix NOTICE for credits and licences."
        )
        shell.show()
    except BaseException as error:
        _cleanup_failure(shell, error)
        raise
    return shell


def _preview(shell: Any, studio: Doctor) -> Any:
    return fontui.glyph_view(
        studio.font(),
        shell.widget,
        layer=studio.current,
        controls=False,
        read_only=True,
        label_prefix=studio.APP,
        hint_check=shell.hint_check,
    )
