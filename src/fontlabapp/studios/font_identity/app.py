# this_file: src/fontlabapp/studios/font_identity/app.py
# SPDX-License-Identifier: Apache-2.0
"""Font Identity keeps names, versions and detached trial export in one window."""

from typing import Any

import fontlabapp.fontui as fontui  # noqa: PLR0402 - avoid root lazy native exports


def show(
    parent: Any = None, *, package: Any = None, font: Any = None, tab: str | None = None
) -> Any:
    """Open all identity tasks with their original guarded writers."""
    return fontui.identity_studio(
        "Font Identity",
        (
            fontui.identity_route(
                "Names and Credits",
                lambda parent: fontui.identity_panel(
                    "fonts.identity_tools.font_identity.names",
                    "panel_type",
                    parent,
                    factory_type=True,
                ),
                short_title="Names && credits",
                refresh="refresh",
                refresh_help="Compares the text in the fields with the current font again. Keeps your edits.",
                preview_help="Lists the names and credits that will change. Check the style name for this master before applying.",
                apply="apply",
                apply_help="Updates the font’s names and credits. Only the current master gets the new style name. FontLab may need a second Undo to restore the previous values.",
            ),
            fontui.identity_route(
                "Bump Font Version",
                lambda parent: fontui.identity_panel(
                    "fonts.identity_tools.font_identity.version",
                    "panel_type",
                    parent,
                    factory_type=True,
                ),
                short_title="Version",
                refresh="refresh",
                refresh_help="Reads the font’s version again and recalculates the next version and optional notes.",
                preview_help="Shows the next version number and name, with any dated notes to add to each master.",
                apply="apply",
                apply_help="Updates the version number and name for the whole font and appends the notes shown. FontLab may need a second Undo to restore the previous values.",
            ),
            fontui.identity_route(
                "Trial Font Maker",
                lambda parent: fontui.identity_panel(
                    "fonts.identity_tools.font_identity.trial",
                    "studio_panel_type",
                    parent,
                    factory_type=True,
                ),
                short_title="Trial copies",
                refresh="refresh_exports",
                refresh_help="Checks the export folder again for new or changed files. Use selection updates the glyph list separately.",
                preview_help="Lists the trial copies to create from the selected glyphs and any exports to skip. The copies also keep .notdef and required components.",
                apply="apply",
                apply_label="Make copies",
                apply_help="Creates a trial file from each matching static export, keeping the listed glyphs. Existing files and the open font stay unchanged. File creation cannot be undone in FontLab.",
                buttons=("rescan_button",),
            ),
        ),
        parent=parent,
        package=package,
        font=font,
        tab=tab,
    )
