# SPDX-License-Identifier: LGPL-2.1-or-later
"""FreeCAD's own Extrude (Pad, Pocket) joins the areas of a sketch well, and then merges the flat pieces ("Refine").
Where an outline touches itself (a circle that just reaches a line, with the corner beside it left out), that merging
takes the wrong turn at the touching point, and the solid has a fault in it: right in size, but Combine, Fillet and a STEP
file fail on it. Such a step keeps its pieces instead. Looked at right after each compute of an Extrude of several
areas, before the steps that stand on it are computed. No Qt."""

KINDS = ("PartDesign::Pad", "PartDesign::Pocket")
_busy = set()


def settle(obj):
    """True when the step's merging was switched off, because it had put a fault into the solid."""
    if obj.TypeId not in KINDS or not getattr(obj, "Refine", False) or (obj.Document.Name, obj.Name) in _busy:
        return False
    if "Invalid" in obj.State or len((obj.Profile or (None, ()))[1]) < 2:
        return False
    shape = obj.Shape
    if shape.isNull() or not shape.Solids or shape.isValid():
        return False
    base = getattr(obj, "BaseFeature", None)
    if base is not None and not base.Shape.isNull() and not base.Shape.isValid():
        return False  # (the fault was there before)
    key = (obj.Document.Name, obj.Name)
    _busy.add(key)
    try:
        obj.Refine = False
        obj.recompute()
        better = bool(obj.Shape.Solids) and obj.Shape.isValid()
        if not better:
            obj.Refine = True
            obj.recompute()
        return better
    finally:
        _busy.discard(key)
