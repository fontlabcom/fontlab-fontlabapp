# this_file: tests/_embedded_masks.py
"""Give fake layers and glyphs the embedded masks of FontLab 9.2.

``embed(glyph)`` changes the classes of an existing fake glyph and its layers,
so every test module keeps its own fakes. The behaviour is what FontLab
9.2.9835 did in a live run (Issue 280, T06):

- ``getMaskLayer`` returns a view with the owner's id, name, anchors, guides
  and lock; writes to those reach the owner; only the shapes are the mask's.
- ``view == owner``; ``removeLayer(view)`` and ``view.clearMask()`` do nothing.
- ``view.clone()`` copies the owner; ``owner.clone()`` carries the mask.
- ``getMaskLayer(True)`` gives an empty view that ``getMaskLayer(False)`` hides.
- ``owner.clearMask()`` clears the embedded mask, else removes the separate one,
  and ignores the lock.
"""

READ_ONLY = {"advanceWidth", "advanceHeight", "isVisible", "isLocked", "isService"}


class View:
    """The mask of ``owner``. Everything but the shapes belongs to the owner."""

    isGeometryView = isMaskLayer = isService = True
    hasMask = hasEmbeddedMask = hasLegacyMask = False
    autoLayer = isMasterLayer = False

    def __init__(self, owner):
        object.__setattr__(self, "ownerLayer", owner)

    def __getattr__(self, name):
        return getattr(self.ownerLayer, name)

    def __setattr__(self, name, value):
        if name not in READ_ONLY:
            setattr(self.ownerLayer, name, value)

    def __eq__(self, other):
        return getattr(other, "id", None) == self.ownerLayer.id

    __hash__ = None

    @property
    def shapes(self):
        return list(self.ownerLayer.embedded)

    def addShape(self, shape):  # noqa: N802 - native API
        return self.insertShape(len(self.ownerLayer.embedded), shape)

    def insertShape(self, index, shape):  # noqa: N802 - native API
        if getattr(self.ownerLayer, "fail_mask_insert", 0):
            self.ownerLayer.fail_mask_insert -= 1
            if not self.ownerLayer.fail_mask_insert:
                raise RuntimeError("insert failed")
        self.ownerLayer.embedded.insert(index, shape)
        return shape

    def removeShape(self, shape):  # noqa: N802 - native API
        found = [s for s in self.ownerLayer.embedded if s.id != shape.id]
        self.ownerLayer.embedded[:] = found

    def getMaskLayer(self, create):  # noqa: N802 - native API
        return self.ownerLayer

    def clearMask(self):  # noqa: N802 - native API
        pass


def _layer_type(base):
    class Embedding(base):
        isGeometryView = False

        @property
        def ownerLayer(self):  # noqa: N802 - native API
            return self

        @property
        def hasEmbeddedMask(self):  # noqa: N802 - native API
            return bool(self.embedded)

        @property
        def hasLegacyMask(self):  # noqa: N802 - native API
            return not self.isMaskLayer and super().getMaskLayer(False) is not None

        def getMaskLayer(self, create):  # noqa: N802 - native API
            if self.isMaskLayer:  # a separate mask answers with its foreground
                name = self.name.removeprefix("mask.")
                return next((x for x in self.glyph.layers if x.name == name), None)
            if not self.embedded:
                found = super().getMaskLayer(False)
                if found is not None or not create:
                    return found
            return View(self)

        def clearMask(self):  # noqa: N802 - native API
            if self.embedded:
                self.embedded.clear()
            elif (found := super().getMaskLayer(False)) is not None:
                self.glyph.removeLayer(found)

        def clone(self):
            made = _upgrade(super().clone())
            made.embedded = [s.clone() for s in self.embedded]
            return made

    return Embedding


def _glyph_type(base):
    class Embedding(base):
        def removeLayer(self, layer):  # noqa: N802 - native API
            if not isinstance(layer, View):
                super().removeLayer(layer)

    return Embedding


def _upgrade(layer):
    layer.__class__ = _layer_type(type(layer))
    layer.embedded = []
    return layer


def embed(glyph, *names):
    """Upgrade ``glyph``; move the separate masks of the named layers inside them.

    Without names every separate mask moves, as FontLab does for simple masks.
    """
    for layer in glyph.layers:
        _upgrade(layer)
    glyph.__class__ = _glyph_type(type(glyph))
    for mask in [x for x in glyph.layers if x.name.startswith("mask.")]:
        name = mask.name.removeprefix("mask.")
        if names and name not in names:
            continue
        body = glyph.findLayer(name)
        glyph.layers.remove(mask)
        body.embedded = list(mask.shapes)
    return glyph
