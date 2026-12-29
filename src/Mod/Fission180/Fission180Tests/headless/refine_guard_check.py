# SPDX-License-Identifier: LGPL-2.1-or-later
"""An Extrude of several areas whose merging gives a solid with a fault keeps its pieces, and
the look for that fault costs only what the step made (refine_guard.py), in real FreeCAD without a
window; run by Fission180Tests/unit/test_refine_guard_freecad.py. Prints "refine guard BAD <what>"
for every failed check and "refine guard done <n>" at the end.

The outline: two circles of radius 4 and two L shapes, the second pair 1 to the right and 2 down;
a circle touches the corner of an L. Every area is taken but the smallest-but-two, beside that
corner. Alone, on top of a slab with 100 holes, and cut into it."""

import FreeCAD as App
import Part

from fission180 import refine_guard, sketch_area_fill

V = App.Vector
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("refine guard %s %s %s" % ("ok" if ok else "BAD", what, detail), flush=True)


def _touching(sketch):
    ell = [(1, -3), (7, -3), (7, 2), (5, 2), (5, 6), (1, 6)]
    for dx, dy in ((0, 0), (1, -2)):
        sketch.addGeometry(Part.Circle(V(dx - 3, dy - 3, 0), V(0, 0, 1), 4), False)
        at = [V(x + dx, y + dy, 0) for x, y in ell]
        sketch.addGeometry([Part.LineSegment(a, b) for a, b in zip(at, at[1:] + at[:1])], False)


def _areas(sketch):
    """All of them but the one beside the corner (0.3471 mm2)."""
    faces = sketch.InternalShape.Faces
    out = ["InternalFace%d" % (i + 1) for i, f in enumerate(faces) if abs(f.Area - 0.3471) > 1e-3]
    _print(len(out) == len(faces) - 1 == 10, "the areas of the outline", len(faces))
    return out


class Slab:
    """A first step with 100 holes."""

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        slab = Part.makeBox(60, 60, 10, V(-20, -20, -10))
        holes = [
            Part.makeCylinder(1, 10, V(-18 + 4 * i, 12 + 2.6 * j, -10))
            for i in range(10)
            for j in range(10)
        ]
        obj.Shape = slab.cut(Part.makeCompound(holes))


class Checked:
    """Counts FreeCAD's checks of whole solids while the block runs."""

    def __enter__(self):
        self.real, self.whole = refine_guard._new_faces_sound, 0

        def counted(shape, base):
            sound = self.real(shape, base)
            self.whole += not sound
            return sound

        refine_guard._new_faces_sound = counted
        return self

    def __exit__(self, *_error):
        refine_guard._new_faces_sound = self.real


def _step(kind, slab, outline, what, helper=False):
    """(the step, how often a whole solid was checked)"""
    doc = App.newDocument("refine_guard_check")
    body = doc.addObject("PartDesign::Body", "Body")
    if slab:
        Slab(body.newObject("PartDesign::FeaturePython", "Slab"))
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.MakeInternals = True
    areas = outline(sketch)
    doc.recompute()
    step = body.newObject(kind, "Step")
    areas = areas or _areas(sketch)
    if helper:  # (the areas in an object of their own, as an Extrude of picked areas may have them)
        holder = doc.addObject("Part::Feature", "Areas")
        holder.Shape = Part.makeCompound([sketch.InternalShape.getElement(a[8:]) for a in areas])
        step.Profile = (holder, [])
    else:
        step.Profile = (sketch, areas)
    step.Length = 5
    step.Refine = True
    with Checked() as checked:
        doc.recompute()
    _print(step.isValid() and step.Shape.isValid(), "%s: a sound solid" % what, step.State)
    return step, checked.whole


def _apart(sketch):
    for x in (0, 10):
        sketch.addGeometry(Part.Circle(V(x, 0, 0), V(0, 0, 1), 3), False)
    return ["InternalFace1", "InternalFace2"]


def main():
    sketch_area_fill.install()
    for kind, slab, what, helper in (
        ("PartDesign::Pad", False, "alone", False),
        ("PartDesign::Pad", True, "on a slab", False),
        ("PartDesign::Pocket", True, "cut into a slab", False),
        ("PartDesign::Pad", True, "areas in a helper", True),
    ):
        step, _whole = _step(kind, slab, _touching, what, helper)
        area = sum(f.Area for f in step.Document.getObject("Sketch").InternalShape.Faces) - 0.3471
        base = step.BaseFeature.Shape.Volume if slab else 0.0
        volume = base + (-1 if "Pocket" in kind else 1) * area * 5
        _print(abs(step.Shape.Volume - volume) < 0.01, "%s: its size" % what, step.Shape.Volume)
        _print(not step.Refine, "%s: it keeps its pieces" % what)
        step.Refine = True  # (as FreeCAD merges it, without the guard)
        refine_guard._busy.add((step.Document.Name, step.Name))
        step.recompute()
        refine_guard._busy.clear()
        _print(not step.Shape.isValid(), "%s: merged it has a fault (else this shows nothing)" % what)
        App.closeDocument(step.Document.Name)
    step, whole = _step("PartDesign::Pad", True, _apart, "two discs on a slab")
    _print(step.Refine and whole == 0, "nothing wrong: the whole solid is not checked", whole)
    doc, seen, look = step.Document, [], refine_guard._look_of
    more = doc.Body.newObject("PartDesign::Pad", "More")
    more.Profile, more.Length, more.Refine = step.Profile, 8, True
    refine_guard._look_of = lambda face: seen.append(face) or look(face)
    doc.recompute()
    refine_guard._look_of = look
    faces = len(more.Shape.Faces)  # (106 of the slab, and the discs)
    _print(faces >= 110 and 0 < len(seen) < 12, "faces a step left alone are not measured", "%d of %d" % (len(seen), faces))
    App.closeDocument(step.Document.Name)
    print("refine guard done %d" % _count[0], flush=True)
