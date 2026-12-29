# SPDX-License-Identifier: LGPL-2.1-or-later
"""FreeCAD's own Extrude (Pad, Pocket) joins the areas of a sketch well, and then merges the flat pieces ("Refine").
Where an outline touches itself (a circle that just reaches a line, with the corner beside it left out), that merging
takes the wrong turn at the touching point, and the solid has a fault in it: right in size, but Combine, Fillet and a STEP
file fail on it. Such a step keeps its pieces instead. Looked at right after each compute of an Extrude of several
areas, before the steps that stand on it are computed. No Qt."""

from itertools import chain

KINDS = ("PartDesign::Pad", "PartDesign::Pocket")
_busy = set()


def _new_faces_sound(shape, base):
    """The merging can only spoil a face that it makes, so those are looked at: FreeCAD's check of the whole solid took
    half as long again as building it, for every step of a part with some hundred faces. False (look at the whole) for a
    first step, when a face has a fault, or when the faces leave a gap."""
    if base is None or base.Shape.isNull() or not all(shell.isClosed() for shell in shape.Shells):
        return False
    old, new = base.Shape.Faces, []
    kept, at = [False] * len(old), 0
    # (Most faces are those of the step before, and in its order: only the others are measured. isPartner, not isSame:
    # FreeCAD gives them another location object with each step, and whether a face is sound does not depend on it.)
    for face in shape.Faces:
        for i in chain(range(at, len(old)), range(at)):
            if face.isPartner(old[i]):
                kept[i], at = True, i + 1
                break
        else:
            new.append(face)
    before = {_look_of(face) for face, stays in zip(old, kept) if not stays} if new else ()
    return all(_look_of(face) in before or face.isValid() for face in new)


def _look_of(face):
    """The same for a face the step left alone: its box, the length and number of its edges."""
    box = face.BoundBox
    sizes = (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax, face.Length)
    return tuple(round(size, 5) for size in sizes) + (face.countElement("Edge"),)


def _several_areas(obj):
    """The step is built from more than one area: listed in the step, or the faces of the profile itself (a helper that
    holds the areas: the step lists none)."""
    profile, names = obj.Profile or (None, ())
    if names or profile is None:
        return len(names) > 1
    return len(profile.Shape.Faces) > 1


def settle(obj):
    """True when the step's merging was switched off, because it had put a fault into the solid."""
    if (
        obj.TypeId not in KINDS
        or not getattr(obj, "Refine", False)
        or (obj.Document.Name, obj.Name) in _busy
    ):
        return False
    if "Invalid" in obj.State or not _several_areas(obj):
        return False
    shape = obj.Shape
    base = getattr(obj, "BaseFeature", None)
    if shape.isNull() or not shape.Solids or _new_faces_sound(shape, base) or shape.isValid():
        return False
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
