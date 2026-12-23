# this_file: src/fontlabapp/studios/character_consistency/app.py
# SPDX-License-Identifier: Apache-2.0
"""Case, character coverage and instance style links in one studio."""

PROOF_LIMIT = 60


def show(
    *,
    parent: object = None,
    font: object = None,
    package: object = None,
    tab: str | None = None,
) -> object:
    """Open the exact retained case/coverage/style actions with a text preview."""
    import fontlabapp.fontui as fontui

    routes = (
        fontui.identity_route(
            "Case Pairs",
            lambda parent: fontui.identity_panel(
                "glyphs.identity_tools.character_consistency.case_pairs",
                "CasePairs",
                parent,
            ),
            preview="reload",
            refresh_help="Looks up the other case of each glyph selected in the Font window. With no selection, it checks the current glyph if available.",
            preview_help="Checks the current selection again and shows each glyph beside its case partner, where one exists.",
            preview_text=lambda panel: "".join(
                "/" + name
                for glyph, partner, _ in panel.pairs[:PROOF_LIMIT]
                for name in (glyph, partner)
                if name
            ),
            apply_help="Selects all available case partners in the Font window. The original glyphs stay selected only if you tick Keep originals.",
            apply="select_counterparts",
            glyph_column=0,
            apply_label="Select counterparts",
            buttons=("reload_button", "close_button", "select_button"),
        ),
        fontui.identity_route(
            "Character Set Compare",
            lambda parent: fontui.identity_panel(
                "glyphs.identity_tools.character_consistency.character_set_compare",
                "CharsetCompare",
                parent,
            ),
            short_title="Coverage",
            refresh="refresh",
            refresh_help="Checks the text against the current font’s encoded characters again.",
            preview_help="Compares the text with the whole font. The proof shows matching glyphs from the first 60 characters.",
            preview_text=lambda panel: "".join(
                "/" + panel.available[char]
                for char in panel.text.toPlainText()[:PROOF_LIMIT]
                if char in panel.available
            ),
            preview_signals=(("text", "textChanged"),),
            preview="refresh",
            buttons=("close_button",),
        ),
        fontui.identity_route(
            "Style Linker",
            lambda parent: fontui.identity_panel(
                "glyphs.identity_tools.character_consistency.style_linker",
                "panel_type",
                parent,
                factory_type=True,
            ),
            short_title="Style links",
            refresh="read_font",
            refresh_help="Reads the current font’s exportable instances and updates the proposed links.",
            preview_help="Matches Bold, Italic and Oblique as whole words in typographic style names across all exportable instances. Width values are ignored. Use distinct names for each width and set the base style group explicitly in Font Info.",
            apply_help="Copies the base style group and sets the Bold and Italic flags on exportable instances marked ‘link’. Undo with Edit > Undo.",
            preview="read_font",
            apply="write_links",
            apply_label="Apply style links",
            buttons=("refresh_button", "close_button", "apply_button"),
        ),
    )
    return fontui.identity_studio(
        "Character Consistency",
        routes,
        preview="tmetrics",
        parent=parent,
        font=font,
        package=package,
        tab=tab,
    )
