# this_file: src/fontlabapp/glyphs/identity_tools/character_consistency/common.py
# SPDX-License-Identifier: Apache-2.0
"""GlyphData production names for the Common Glyphs report in Coverage."""

from collections.abc import Callable

from fontlabapp.glyphs.common.model import Production


def metadata(name: str, *, checkpoint: Callable) -> Production:
    """Keep unknown names explicit when GlyphData only sanitized its input."""
    checkpoint()
    from fontTools.agl import AGL2UV
    from glyphsLib import glyphdata

    record = glyphdata.get_glyph(name)
    checkpoint()
    data = glyphdata.GLYPHDATA

    def entry(key: str) -> dict[str, str]:
        checkpoint()
        for index in (data.names, data.alternative_names, data.production_names):
            if key in index:
                return index[key]
        return {}

    def production(key: str) -> str | None:
        return key if key in AGL2UV else entry(key).get("production")

    if not record.production_name:
        return Production(None, "unknown")
    if entry(name):
        return Production(record.production_name, "database")
    base = name.partition(".")[0]
    parts = [production(part) for part in base.split("_")]
    # GlyphData falls back to sanitizing if a nonfinal component has a suffix.
    if production(base) or (
        len(parts) > 1 and all(parts) and not any("." in (p or "") for p in parts[:-1])
    ):
        return Production(record.production_name, "derived")
    return Production(None, "unknown")
