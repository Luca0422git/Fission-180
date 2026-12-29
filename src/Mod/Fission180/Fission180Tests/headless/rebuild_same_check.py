# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design built again and again, by changes, Undo and Redo, stays the same design (real FreeCAD, no window; run by
Fission180Tests/unit/test_rebuild_same_freecad.py). Prints "rebuild same check BAD <what>" for every failed check and
"rebuild same check done <n>" at the end.

The kernel made the corners that two Extrudes nearly share looser at each build, in the sketch itself: after some
changes, undos and redos a later step was a solid with a fault in it, and the steps after it were in error (2026-12-28)."""

import FreeCAD as App
import Part

V = App.Vector
_count = [0]


def _say(ok, what, detail=""):
    _count[0] += 1
    print("\nrebuild same check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _outline(sketch, points):
    for a, b in zip(points, points[1:] + points[:1]):
        sketch.addGeometry(Part.LineSegment(V(*a, 0), V(*b, 0)), False)


def design():
    """A plate, and a block over its edge whose side misses the plate's by 0.00005 mm; a pocket the same way."""
    doc = App.newDocument("Again")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    near = 0.00005
    outlines = (
        ("Plate", "PartDesign::Pad", 5, [(0, 0), (40, 0), (40, 30), (0, 30)]),
        ("Block", "PartDesign::Pad", 9, [(-10, near), (15, near), (15, 20), (-10, 20)]),
        ("Notch", "PartDesign::Pocket", 2, [(30, near), (45, near), (45, 10), (30, 10)]),
    )
    for name, kind, length, points in outlines:
        sketch = body.newObject("Sketcher::SketchObject", name + "Plan")
        _outline(sketch, points)
        step = body.newObject(kind, name)
        step.Profile = sketch
        step.Length = length
        if name == "Notch":
            step.Reversed = True  # (up from the plate's underside)
        doc.recompute()
    return doc


def looks(doc):
    """Every step: its state, size, faces, whether it is sound, and how loose."""
    out = {}
    for obj in doc.Objects:
        shape = getattr(obj, "Shape", None)
        out[obj.Name] = (obj.isValid(), "Touched" in obj.State)
        if shape is not None and not shape.isNull():
            size = round(shape.Volume, 6) if shape.Solids else 0
            out[obj.Name] += (size, len(shape.Faces), shape.isValid(), "%.2e" % shape.getTolerance(1))
    return out


def differ(one, other):
    return {k: (one.get(k), other.get(k)) for k in set(one) | set(other) if one.get(k) != other.get(k)}


def rebuilt(doc):
    """Built again as after an Undo that cannot vouch for the shapes."""
    doc.getObject("Plate").touch()
    doc.recompute()


def holders(doc):
    """What only holds a sketch (its Body) is no reason to compute it, and the steps on it, again."""
    from fission180 import sketch_tolerance

    after, sketch_tolerance.after_compute = sketch_tolerance.after_compute, lambda doc, names: None
    try:
        rebuilt(doc)
        _say(sketch_tolerance.loosened(doc.PlatePlan), "the build made the plate's sketch looser (else this checks nothing)")
        doc.Plate.touch()  # (what the window does just before a compute)
        asked = {o.Name for o in sketch_tolerance.before_compute(doc)}
        _say({"PlatePlan", "BlockPlan"} <= asked, "before a compute, the sketches of its steps are asked", asked)
        doc.recompute()
        doc.PlatePlan.touch()
        with sketch_tolerance.alone(doc.PlatePlan):  # (an open sketch, as Finish Sketch begins: sketch_put_back)
            asked = sketch_tolerance.before_compute(doc)
        _say(not asked, "a sketch computed alone: no other sketch is", [o.Name for o in asked])
        doc.recompute()
    finally:
        sketch_tolerance.after_compute = after
    doc.Body.touch()
    _say(sketch_tolerance.before_compute(doc) == [], "the Body alone: no sketch is computed again")
    built = []

    class Built:
        def slotRecomputedObject(self, obj):
            built.append(obj.Name)

    watch = Built()
    App.addDocumentObserver(watch)
    try:
        doc.Body.touch()
        doc.recompute()
    finally:
        App.removeDocumentObserver(watch)
    _say(not {"PlatePlan", "Plate", "Block"} & set(built), "...and no step", built)


def main():
    from fission180.ai import headless

    headless.HeadlessHost()  # (starts what watches over a design)
    doc = design()
    try:
        rebuilt(doc)
        thin = looks(doc)
        _say(all(row[0] for row in thin.values()), "every step is right", thin)
        doc.openTransaction("thicker")
        doc.Plate.Length = 6
        doc.recompute()
        doc.commitTransaction()
        thick = looks(doc)
        for turn in range(8):
            doc.undo()
            rebuilt(doc)
            _say(looks(doc) == thin, "undo %d: every step as it was" % turn, differ(thin, looks(doc)))
            doc.redo()
            rebuilt(doc)
            _say(looks(doc) == thick, "redo %d: every step as it was" % turn, differ(thick, looks(doc)))
        for step, first in (("Plate", 6), ("Block", 9), ("Notch", 2)):
            for turn in range(8):
                setattr(doc.getObject(step), "Length", first + 0.1 * turn)
                doc.recompute()
            doc.getObject(step).Length = first
            doc.recompute()
            now = looks(doc)
            _say(now == thick, "eight changes of the %s and back: every step as it was" % step, differ(thick, now))
        holders(doc)
    finally:
        App.closeDocument(doc.Name)
    print("\nrebuild same check done %d" % _count[0], flush=True)
