# this_file: src/fontlabapp/studios/glyph_identity/app.py
# SPDX-License-Identifier: Apache-2.0
"""Glyph naming and Unicode tools in one captured-font studio."""


def show(
    *,
    parent: object = None,
    font: object = None,
    package: object = None,
    tab: str | None = None,
) -> object:
    """Open the name and Unicode tools with their own result tables."""
    import fontlabapp.fontui as fontui

    def first_glyph(panel: object) -> tuple[str, str | None]:
        """Show a glyph as soon as the tab opens; a click then chooses another one."""
        return panel.page.glyph(panel.glyph_list), None

    recheck = " Rechecks the font before writing. If the changes differ, refresh and preview again."
    routes = (
        fontui.identity_route(
            "Batch Rename",
            lambda parent: fontui.identity_panel(
                "glyphs.identity_tools.glyph_identity.batch_rename",
                "_dialog_type",
                parent,
                factory_type=True,
            ),
            short_title="Rename",
            refresh_help="Reads the Font window selection again. If nothing is selected, the current glyph is used when available.",
            preview_help="Lists the matching names in the chosen scope. A tick means the name is available and the glyph can be renamed.",
            apply_label="Rename",
            apply_help="Renames the glyphs marked ✓ in one Undo step. Kerning and feature code keep the old names. Check components after renaming."
            + recheck,
            apply="apply",
            glyph_column=0,
            preview_target=first_glyph,
            buttons=("reload_button", "close_button", "apply_button"),
        ),
        fontui.identity_route(
            "Suffix Tool",
            lambda parent: fontui.identity_panel(
                "glyphs.identity_tools.glyph_identity.suffix_tool",
                "_dialog_type",
                parent,
                factory_type=True,
            ),
            short_title="Suffix",
            refresh_help="Reads the Font window selection again. If nothing is selected, the current glyph is used when available.",
            preview_help="Lists suffix changes for the selected glyphs and any code points they would lose.",
            apply_label="Rename",
            apply_help="Renames the glyphs marked ✓ in one Undo step. Clear Unicode removes all code points from each renamed glyph. Kerning and feature code keep the old names. Check components after renaming."
            + recheck,
            apply="apply",
            glyph_column=0,
            preview_target=first_glyph,
            buttons=("reload_button", "close_button", "apply_button"),
        ),
        fontui.identity_route(
            "Unicode From Names",
            lambda parent: fontui.identity_panel(
                "glyphs.identity_tools.glyph_identity.unicode_from_names",
                "_dialog_type",
                parent,
                factory_type=True,
            ),
            short_title="Unicode",
            refresh_help="Reads the Font window selection again. If nothing is selected, the current glyph is used when available.",
            preview_help="Checks the chosen glyph names against Unicode assignments across the whole font. A code point already used by another glyph stays where it is.",
            apply_label="Assign Unicode",
            apply_help="Sets one code point on each glyph marked ‘assign’ in one Undo step. Close all Glyph windows and activate the Font window first."
            + recheck,
            apply="apply",
            glyph_column=0,
            preview_target=first_glyph,
            buttons=("reload_button", "close_button", "apply_button"),
        ),
        fontui.identity_route(
            "Duplicate Unicodes",
            lambda parent: fontui.identity_panel(
                "glyphs.identity_tools.glyph_identity.duplicate_unicodes",
                "studio_panel",
                parent,
            ),
            preview="update_actions",
            apply="apply",
            short_title="Duplicates",
            refresh_help="Scans the whole font again and resets the ticks. The first glyph with this primary code point stays unticked, or the first in font order if none has it as primary.",
            preview_help="Counts one tick per glyph and code point. Leave at least one glyph unticked for each character you want to keep.",
            apply_label="Remove ticked",
            apply_help="Removes all occurrences of each ticked code point from that glyph in one Undo step. Close all Glyph windows and activate the Font window first. Automatic layers or their bases can prevent the whole edit.",
            preview_target=lambda panel: next(
                (
                    (name, None)
                    for (name, _code), item in panel.items.items()
                    if item == panel.tree.currentItem()
                ),
                None,
            ),
            preview_signals=(("tree", "itemSelectionChanged"),),
            buttons=("reload_button", "close_button", "apply_button"),
        ),
    )
    return fontui.identity_studio(
        "Glyph Identity",
        routes,
        preview="tglyph",
        parent=parent,
        font=font,
        package=package,
        tab=tab,
    )
