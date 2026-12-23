# this_file: src/fontlabapp/studios/glyph_labels/app.py
# SPDX-License-Identifier: Apache-2.0
"""Glyph notes, tags and marks retain their existing guarded writers in one shell."""

from typing import Any


def show(
    *, parent: Any = None, font: Any = None, package: Any = None, tab: str | None = None
) -> Any:
    import fontlabapp.fontui as fontui  # noqa: PLR0402 - studio boundary uses public module

    Route, assemble = fontui.identity_route, fontui.identity_studio
    different = tab == "Select Different Mark Colours"
    selection = "Reads the Font window selection again, or the current glyph if nothing is selected."
    skips = "Glyphs with automatic layers or no layers are skipped."

    routes = (
        Route(
            "Batch Glyph Notes",
            lambda owner: fontui.identity_panel(
                "glyphs.identity_tools.glyph_labels.batch_glyph_notes",
                "_dialog_type",
                owner,
                factory_type=True,
            ),
            short_title="Batch notes",
            preview="refresh",
            apply="apply",
            refresh_help=selection,
            preview_help="Compares the old and new notes for the listed glyphs. An empty replacement clears their notes.",
            apply_help=f"Writes the changed notes across all masters in one Undo step. {skips}",
        ),
        Route(
            "Glyph Notes",
            lambda owner: fontui.identity_panel(
                "glyphs.identity_tools.glyph_labels.glyph_notes",
                "_dialog_type",
                owner,
                factory_type=True,
            ),
            short_title="Note",
            preview="edited",
            apply="apply",
            apply_label="Save note",
            refresh_help="Lists all glyph notes and opens the first selected glyph or the current glyph. An unsaved note stays in the editor.",
            preview_help="Checks whether the note for this glyph has changed and whether you can save it.",
            apply_help="Replaces this glyph’s note for all masters in one Undo step. Saving an empty note clears it.",
        ),
        Route(
            "Glyph Tags",
            lambda owner: fontui.identity_panel(
                "glyphs.identity_tools.glyph_labels.controls", "tags", owner
            ),
            short_title="Tags",
            preview="update_buttons",
            apply="apply_staged",
            refresh_help=selection + " Clears the ticks in the tag list.",
            preview_help="Checks the typed tag or the tags ticked for removal. The glyphs keep their tags until you apply the change.",
            apply_help=f"Adds the typed tag or removes the ticked tags from the listed glyphs in one Undo step. {skips}",
            buttons=("add_button", "remove_button"),
        ),
        Route(
            "Mark Color Palette",
            lambda owner: fontui.identity_panel(
                "glyphs.identity_tools.glyph_labels.controls", "marks", owner
            ),
            short_title="Marks",
            apply="apply_staged",
            refresh_help=selection,
            preview_help="Shows the current marks on the listed glyphs. The colour you chose replaces them only when you apply it.",
            apply_help=f"Replaces the marks on the listed glyphs in one Undo step. None clears the marks. {skips}",
        ),
        Route(
            "Select by Mark",
            lambda owner: fontui.identity_panel(
                "glyphs.identity_tools.glyph_labels.different_colours",
                "different" if different else "Panel",
                owner,
            ),
            short_title="Select",
            refresh="refresh",
            preview="preview",
            apply="apply",
            apply_label="Select",
            invalidate_on=lambda panel: panel.mode.currentIndexChanged,
            refresh_help="Lists the font’s marks again or finds colours missing from the current selection.",
            preview_help="Checks the chosen rows or lists glyphs with other colours. The Font window selection stays as it is.",
            apply_help="Selects glyphs with the chosen marks, replacing the selection unless Add is on. Other colours always adds to the selection and skips hidden glyphs.",
            buttons=("select_button",),
        ),
    )
    return assemble(
        "Glyph Labels",
        routes,
        check_font=True,
        parent=parent,
        font=font,
        package=package,
        tab="Select by Mark" if different else tab,
    )
