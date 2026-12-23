# this_file: src/fontlabapp/fontui/_glyph_pane.py
# SPDX-License-Identifier: Apache-2.0
"""The glyph preview of the tools that list glyphs; import it from ``hosting``."""

from typing import Any

from .tglyph_model import default_layer
from .ttext import TText


class GlyphPane(TText):
    """A ``TText`` with the calls of the older ``Preview``: ``set_glyph`` and ``font``.

    ``font`` may change, or be None while the tool has no font to show.
    """

    has_bar = True

    def __init__(self, font: Any, name: str | None = None, parent: Any = None):
        super().__init__(font, parent, name=name, mode="glyph")

    @property
    def name(self) -> str | None:
        """The glyph on show, or None."""
        return self.model.name

    def set_glyph(self, name: str | None) -> None:
        if self.model.font is not self.font:  # the layer name belongs to the old font
            self.model.layer = default_layer(self.font)
            self.lines_model.current = None
        self.model.font = self.lines_model.font = self.font
        self._forget()
        self.load(name)
