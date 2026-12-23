# this_file: src/fontlabapp/studios/encoding_order/app.py
# SPDX-License-Identifier: Apache-2.0
"""Encoding and Order previews all encodings and exports explicit order files."""

from typing import Any

import fontlabapp.fontui as fontui  # noqa: PLR0402 - avoid root lazy native exports
from fontlabapp.core import scripting

PROOF_LIMIT = 60


def _selection_proof(panel: Any) -> str:
    """Show the selection or current glyph until a table row takes over."""
    return "".join(
        "/" + name for name in scripting.names_selected_names(limit=PROOF_LIMIT)
    )


def _row_proof(panel: Any) -> str:
    """Show the glyphs of the chosen row, else the selection."""
    return panel.proof_text(PROOF_LIMIT) or _selection_proof(panel)


def show(
    parent: Any = None, *, package: Any = None, font: Any = None, tab: str | None = None
) -> Any:
    """Open ordering, encoding insertion and Unicode coverage with a proof pane."""
    return fontui.identity_studio(
        "Encoding and Order",
        (
            fontui.identity_route(
                "Glyph Order Preview and Export",
                lambda parent: fontui.identity_panel(
                    "fonts.identity_tools.encoding_order.order",
                    "panel_type",
                    parent,
                    factory_type=True,
                ),
                short_title="Glyph order",
                preview_text=_row_proof,
                preview_signals=(("table", "itemSelectionChanged"),),
                refresh="refresh",
                refresh_help="Reads the current order and Unicode values for every glyph in the font.",
                preview_help="Recalculates the export order for all glyphs using Sort by. The New index column shows the order in the file.",
                apply="apply",
                apply_label="Export order…",
                apply_help="Saves one glyph name per line as UTF-8 text. The font’s glyph order stays unchanged. Replacing a file cannot be undone.",
            ),
            fontui.identity_route(
                "Paste Glyph Order Encoding",
                lambda parent: fontui.identity_panel(
                    "fonts.identity_tools.encoding_order.paste",
                    "panel_type",
                    parent,
                    factory_type=True,
                ),
                short_title="Paste names",
                preview_text=lambda panel: panel.proof_text(),
                refresh="read_source",
                refresh_help="Reads the font order again and uses the first selected glyph as the new insertion point. Keeps your pasted text.",
                preview="preview_order",
                preview_help="Moves the pasted names before the selected glyph in the preview. Repeated and unknown names are skipped.",
                apply="choose_file",
                apply_label="Save encoding…",
                apply_help="Saves the complete order of supported glyph names to a new .enc file. Use File > Import > Encoding to see it in FontLab. Existing files and the font’s glyph indices stay unchanged.",
            ),
            fontui.identity_route(
                "Unicode Ranges and Codepages",
                lambda parent: fontui.identity_panel(
                    "fonts.identity_tools.encoding_order.ranges",
                    "panel_type",
                    parent,
                    factory_type=True,
                ),
                short_title="Coverage",
                preview_text=_row_proof,
                preview_signals=(("table", "itemSelectionChanged"),),
                refresh="refresh",
                refresh_help="Checks all Unicode assignments in the font again. Shows the ranges present and counts missing printable characters for each single-byte codepage.",
                preview=None,
                buttons=("apply_button",),
            ),
        ),
        preview="tmetrics",
        parent=parent,
        package=package,
        font=font,
        tab=tab,
    )
