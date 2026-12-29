# SPDX-License-Identifier: LGPL-2.1-or-later
"""What was worked out from the shape of an object, kept until the object has another shape (no Qt).

    _RIMS = kept_shape.Kept(_rims_of)          # _rims_of(shape): the shape, its placement taken off
    for rim in _RIMS.of(body): ...             # worked out once for each shape of each object

For answers that take a look at every face of a part and are asked for again and again: a drawing of a
big assembly asked for each of its views which of the parts have a modeled thread. The answer goes by the shape
itself (isPartner): moving a part, or the component it stands in, leaves it as it is, and a step that made the same
shape object again too. So `work` gets the shape at its own origin and what it gives is in those coordinates; `place(obj)`
says where they stand in the design. One shape is held for each object; a closed design's go (change_log.closed).

`alike(old shape, new shape)`: asked when an object has another shape; True keeps the answer (a step was computed again
and gave the same part)."""

import FreeCAD as App

from . import change_log


class Kept:
    def __init__(self, work, alike=None):
        self.work, self.alike = work, alike
        self._of = {}  # design -> {name: (shape, answer)}
        change_log._KEEPERS.append(self)

    def of(self, obj):
        """work(obj.Shape without its placement), or None for an object without a shape."""
        shape = getattr(obj, "Shape", None)
        if shape is None or shape.isNull():
            return None
        held = self._of.setdefault(obj.Document.Name, {})
        known = held.get(obj.Name)
        if known is not None and known[0].isPartner(shape) and known[0].Orientation == shape.Orientation:
            return known[1]
        own = _bare(shape)
        same = known is not None and self.alike is not None and self.alike(known[0], own)
        answer = known[1] if same else self.work(own)
        held[obj.Name] = (own, answer)
        return answer

    def forget(self, doc_name=None, names=None):
        if doc_name is None:
            self._of.clear()
        elif names is None:
            self._of.pop(doc_name, None)
        else:
            for name in names:
                self._of.get(doc_name, {}).pop(name, None)


def _bare(shape):
    """The same shape (its faces, not copies of them) at its own origin."""
    import Part

    own = Part.Shape(shape)
    own.Placement = App.Placement()
    return own


def place(obj):
    """Where the coordinates of `work` stand in the design: the shape's own placement in that of the component."""
    own = App.Placement(obj.Shape.Placement)
    parent = obj.getParentGeoFeatureGroup()
    return parent.getGlobalPlacement().multiply(own) if parent is not None else own
