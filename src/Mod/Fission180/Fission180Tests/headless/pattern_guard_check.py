# SPDX-License-Identifier: LGPL-2.1-or-later
"""Copies of a pattern that lie over each other (fission180/pattern_guard.py), in real FreeCAD without a window
(Fission180Tests/unit/test_pattern_guard_freecad.py runs it).

  native   FreeCAD's own pattern of six counterbored holes that cut into one another, on a disc with a round corner: a
           third of one hole stayed full of material (random parts, 2026-12-31). As big as the disc cut by the six holes
           at once, and the step that stands on it too.
  whole    a copy taken out of a result on purpose is put in again: holes, bosses, a mirror; a right result is given back
           as it is, and what a later hole of the same pattern takes away again is not missed.

Prints "[Fission 180] pattern guard OK|BAD <what>" per check, and "... done <n>"."""

import traceback

import FreeCAD as App
import Part

from fission180 import pattern, pattern_guard

V = App.Vector
_checks = {"n": 0}


def check(what, good, more=""):
    _checks["n"] += 1
    print("[Fission 180] pattern guard %s %s%s" % ("OK" if good else "BAD", what, " (%s)" % more if more != "" else ""), flush=True)


def moves(*offsets):
    return [App.Placement(V(*offset), App.Rotation()) for offset in offsets]


def case_whole():
    plate = Part.makeBox(80, 40, 10)
    hole = Part.makeCylinder(5, 10, V(15, 20, 0))
    boss = Part.makeCylinder(5, 6, V(15, 20, 10))
    row = moves((7, 0, 0), (14, 0, 0), (21, 0, 0))
    for name, tool, how in (("holes", hole, "cut"), ("bosses", boss, "add")):
        made = plate.cut(tool) if how == "cut" else plate.fuse(tool)
        copies = [pattern._moved(tool, move) for move in row]
        right = made.cut(copies) if how == "cut" else made.fuse(copies)
        short = made.cut(copies[:2]) if how == "cut" else made.fuse(copies[:2])
        same = pattern_guard.whole(made, right, [(tool, how)], row, name, False)
        check("%s: a right result is given back as it is" % name, same is right)
        cured = pattern_guard.whole(made, short, [(tool, how)], row, name, False)
        check("%s: the copy that was left out is there" % name, abs(cured.Volume - right.Volume) < 1e-3 and cured.isValid(),
              "%.3f, should be %.3f" % (cured.Volume, right.Volume))
    tool = Part.makeCylinder(5, 10, V(37, 20, 0))
    mirror = [("mirror", V(40, 0, 0), V(1, 0, 0))]
    made = plate.cut(tool)
    right = made.cut(pattern._moved(tool, mirror[0]))
    cured = pattern_guard.whole(made, made, [(tool, "cut")], mirror, "Mirror", False)
    check("a mirror image over its original", abs(cured.Volume - right.Volume) < 1e-3, cured.Volume)
    # a boss with a hole through it: the material that the hole takes away again is not a missing boss
    drill = Part.makeCylinder(3, 16, V(15, 20, 0))
    copies = [[pattern._moved(tool, move) for move in row] for tool in (boss, drill)]
    made = plate.fuse(boss).cut(drill)
    right = made.fuse(copies[0]).cut([drill] + copies[1])
    same = pattern_guard.whole(made, right, [(boss, "add"), (drill, "cut")], row, "both", False)
    check("a boss with a hole in it", same is right)
    far = moves((30, 0, 0))
    check("copies beside each other are not looked at", not pattern_guard._over_each_other([hole.BoundBox], far))


def case_native():
    doc = App.newDocument("patternguard")
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        plane = next(o for o in body.Origin.OriginFeatures if o.Role == "XY_Plane")
        disc = body.newObject("PartDesign::AdditiveCylinder", "Disc")
        disc.AttachmentSupport, disc.MapMode = [(plane, "")], "FlatFace"
        disc.Radius, disc.Height = 20.5, 33.0
        doc.recompute()
        hole = body.newObject("PartDesign::SubtractiveCylinder", "Bore")
        hole.AttachmentSupport, hole.MapMode = [(plane, "")], "FlatFace"
        hole.AttachmentOffset = App.Placement(V(-8, -5, 0), App.Rotation())
        hole.Radius, hole.Height = 5.0, 33.0
        doc.recompute()
        axis = next(o for o in body.Origin.OriginFeatures if o.Role == "X_Axis")
        row = body.newObject("PartDesign::LinearPattern", "Row")
        row.Originals, row.Direction, row.Length, row.Occurrences = [hole], (axis, [""]), 14.0, 3
        body.Tip = row
        doc.recompute()
        bores = [Part.makeCylinder(5, 33, V(-8 + 7 * i, -5, 0)) for i in range(3)]
        right = Part.makeCylinder(20.5, 33).cut(bores).Volume
        check("FreeCAD's own pattern of holes over each other", abs(row.Shape.Volume - right) < 0.01 * 5, row.Shape.Volume - right)
        # as if OpenCASCADE had left the last one out
        row.Shape = Part.makeCylinder(20.5, 33).cut(bores[:2])
        check("a copy that is missing in it is made", pattern_guard.settle(row) and abs(row.Shape.Volume - right) < 0.05,
              row.Shape.Volume - right)
        check("and it is not to be computed again", "Touched" not in row.State, row.State)
        check("once", not pattern_guard.settle(row))
        row.Suppressed = True
        doc.recompute()
        alone = Part.makeCylinder(20.5, 33).cut(bores[0]).Volume
        check("switched off: no copies come back", not pattern_guard.settle(row) and abs(row.Shape.Volume - alone) < 0.05,
              row.Shape.Volume - alone)
        row.Suppressed = False
        doc.recompute()
        check("switched on again", abs(row.Shape.Volume - right) < 0.05, row.Shape.Volume - right)
        hole.Suppressed = True
        doc.recompute()
        check("the hole that it repeats switched off: nothing to look at", not pattern_guard.settle(row))
    finally:
        App.closeDocument(doc.Name)


def main():
    for case in (case_whole, case_native):
        try:
            case()
        except Exception as exc:
            traceback.print_exc()
            check("%s raised %r" % (case.__name__, exc), False)
    print("[Fission 180] pattern guard done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
