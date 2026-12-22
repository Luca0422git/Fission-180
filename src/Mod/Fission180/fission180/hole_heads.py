# SPDX-License-Identifier: LGPL-2.1-or-later
"""The countersink or counterbore of a tapped hole kept as it was saved.

FreeCAD's Hole sets its properties one by one when a design opens (and when a hole is copied).
While the thread's size is there and the rest is not yet, a head it thinks too narrow for the
thread is replaced by the standard screw's: a 1/4-20 tapped hole with a 6.35 mm countersink of
90 degrees was saved right and opened as 12.07 mm of 82 degrees (a counterbore 6.3 wide, 2 deep
as 11.36 wide, 6.39 deep), with "HoleCutCustomValues" on as well as off. The part looked right
until the next recompute, which cut the bigger head (the bug hunt, 2026-12-21, FreeCAD 1.1.4).

What the hole cut is saved with it (AddSubShape) and is not touched by the opening: the head is
measured on it and its values put back before anything is computed. Only for holes that came
from a file or a copy: a head changed by hand differs from the last cut too.

The same for the drill diameter of a modeled pipe thread (_pipe_drill).

No Qt; never raises.
"""

import math

from . import log, warn

NEAR = 1e-5  # mm: a face begins at the hole's start within this; values differ above it
_new = {}  # document name -> the names of holes made since its last recompute


def measured(hole):
    """{property: value} of the head on what `hole` last cut, or {} when it has none that can
    be measured."""
    from . import flat_faces
    from . import hole as holes

    cut = str(hole.HoleCutType)
    tool = hole.AddSubShape
    if cut not in ("Countersink", "Counterbore") or tool.isNull() or not tool.Faces:
        return {}
    centre, direction = holes.centres(hole)[0]
    body = holes.owner_body(hole)
    start = holes.to_local(body, centre)
    along = holes.to_local(body, centre + direction) - start
    along.normalize()
    pilot = hole.Diameter.Value / 2.0
    for face in tool.Faces:
        kind = flat_faces.kind(face)
        if kind != ("Cone" if cut == "Countersink" else "Cylinder"):
            continue
        surface = face.Surface
        if abs(abs(surface.Axis.dot(along)) - 1.0) > 1e-9:
            continue
        middle = surface.Apex if kind == "Cone" else surface.Center
        across = middle - start
        depth = across.dot(along)
        if (across - along * depth).Length > NEAR:
            continue  # (another hole of the same step)
        ends = [(v.Point - start).dot(along) for v in face.Vertexes]
        if not ends or abs(min(ends)) > NEAR:
            continue  # (the drill's point, a head lower down)
        if kind == "Cone":
            half = abs(surface.SemiAngle)
            radius = depth * math.tan(half)
            if radius > pilot + NEAR:
                return {
                    "HoleCutCountersinkAngle": math.degrees(2.0 * half),
                    "HoleCutDiameter": 2.0 * radius,
                }
        elif surface.Radius > pilot + NEAR:
            return {"HoleCutDiameter": 2.0 * surface.Radius, "HoleCutDepth": max(ends)}
    return {}


def _pipe_drill(hole):
    """The drill diameter of a modeled pipe thread, which FreeCAD replaces by its own rule's as
    the design opens (a 1/8 NPT hole of 8.737 mm opened as 8.971). True when it was put back."""
    from . import hole as holes

    taper = holes.modeled_taper(hole)
    if taper is None or abs(hole.Diameter.Value - taper.minor) <= NEAR:
        return False
    touched = "Touched" in hole.State
    hole.Diameter = taper.minor
    if not touched:
        hole.purgeTouched()
    return True


def put_back(hole):
    """The head's values as `hole` last cut it, where the opening changed them. True when it
    changed something."""
    pipe = _pipe_drill(hole)
    found = measured(hole)
    if all(abs(getattr(hole, name).Value - value) <= NEAR for name, value in found.items()):
        return pipe
    touched = "Touched" in hole.State
    for name, value in found.items():
        setattr(hole, name, round(value, 6))
    if not touched:
        hole.purgeTouched()  # (the part is already cut so)
    log("%s: its head is %.4g mm wide again, as it was saved" % (hole.Label, found["HoleCutDiameter"]))
    return True


def check(doc):
    """Look at the holes that came into `doc` since its last recompute, once."""
    try:
        if bool(getattr(doc, "Restoring", False)):
            return
        names = _new.pop(doc.Name, ())
    except Exception:
        return
    for name in names:
        try:
            hole = doc.getObject(name)
            if hole is not None:
                put_back(hole)
        except Exception as exc:
            warn("the head of hole %s could not be checked: %s" % (name, exc))


class _Observer:
    def slotCreatedObject(self, obj):
        try:
            if obj.TypeId == "PartDesign::Hole":
                _new.setdefault(obj.Document.Name, []).append(obj.Name)
        except Exception:
            pass

    def slotActivateDocument(self, doc):
        # (an opened design is made the active one when its file is read; Python observers get
        # no other word of it)
        if doc is not None and _new:
            check(doc)

    def slotBeforeRecomputeDocument(self, doc):
        if _new:
            check(doc)
        try:  # (Undo, Redo and Cancel put a hole's properties back one by one too)
            for hole in doc.findObjects("PartDesign::Hole"):
                if hole.Tapered and hole.ModelThread:
                    _pipe_drill(hole)
        except Exception as exc:
            warn("the drill of a pipe thread could not be checked: %s" % exc)

    def slotDeletedDocument(self, doc):
        try:
            _new.pop(doc.Name, None)
        except Exception:
            pass


_observer = None


def install():
    """Watch every document (once). Never raises."""
    global _observer
    if _observer is not None:
        return
    try:
        import FreeCAD as App

        _observer = _Observer()
        App.addDocumentObserver(_observer)
    except Exception as exc:
        warn("holes are not watched: %s" % exc)
