# SPDX-License-Identifier: LGPL-2.1-or-later
"""Geometry of the parity round's MODIFY work (2026-12-22), in real FreeCAD without a window: run
by Fission180Tests/unit/test_modify_parity_freecad.py. Every number is worked out by hand.

Prints "modify parity OK|BAD <what>" per check, "modify parity done <n>".
FISSION180_CASES=snap,round runs only the cases with those names."""

import os
import traceback

import FreeCAD as App
import Part

V = App.Vector
_checks = {"n": 0}


def check(what, ok, got=None):
    _checks["n"] += 1
    print("modify parity %s %s%s" % ("OK" if ok else "BAD", what, "" if ok else ": %s" % (got,)), flush=True)
    return ok


def near(a, b, tol=1e-6):
    return a is not None and abs(a - b) <= tol * max(1.0, abs(b))


# -- the arrows' snap (drag_snap) ------------------------------------------------------------------
def case_snap():
    from fission180 import drag_snap as ds

    box = Part.makeBox(40, 30, 10)
    up = ds.Along(V(20, 15, 10), V(0, 0, 1))
    slanted = Part.makeLine(V(0, 0, 10), V(0, 10, 30))
    ring = Part.makeCircle(5, V(0, 0, 22))
    level = ds.shape_level
    check("a corner at z 0 is -10", near(level(Part.Vertex(0, 0, 0), "Vertex1", up)[0], -10.0))
    check("a circle at z 22 is 12", near(level(ring, "Edge1", up)[0], 12.0))
    check("a slanted edge has no height", level(slanted, "Edge1", up) is None)
    found = level(slanted, "Edge1", up, near=lambda p: True)
    check("its middle is at z 20: 10", found and found[1] == "middle" and near(found[0], 10.0), found)
    check("the mouse beside the middle: nothing", level(slanted, "Edge1", up, lambda p: False) is None)
    bottom = [f for f in box.Faces if near(f.CenterOfMass.z, 0.0)][0]
    side = [f for f in box.Faces if near(f.CenterOfMass.x, 0.0)][0]
    check("a parallel face", near(level(bottom, "Face1", up)[0], -10.0))
    check("an upright face has no height", level(side, "Face1", up) is None)

    rod = [f for f in Part.makeCylinder(6, 20).Faces if f.Surface.TypeId == "Part::GeomCylinder"][0]
    out = ds.ruler(V(6, 0, 10), V(1, 0, 0), rod)
    hole = ds.ruler(V(6, 0, 10), V(-1, 0, 0), rod)
    check("a rod of radius 6 to a point 10 from its axis: +4", near(out.point(V(0, 10, 3)), 4.0))
    check("a hole of radius 6 to the same point: -4", near(hole.point(V(0, 10, 3)), -4.0))
    wide = [f for f in Part.makeCylinder(9, 5).Faces if f.Surface.TypeId == "Part::GeomCylinder"][0]
    aside = [
        f
        for f in Part.makeCylinder(9, 5, V(1, 0, 0)).Faces
        if f.Surface.TypeId == "Part::GeomCylinder"
    ][0]
    check("to a wall of radius 9 round the same axis: +3", near(out.face(wide), 3.0))
    check("not to one round another axis", out.face(aside) is None)
    check("a circle round the axis", near(level(Part.makeCircle(8, V(0, 0, 4)), "Edge1", out)[0], 2.0))

    # the part before the change: its bottom edge counts, the pulled face's new edge does not
    pulled = Part.makeBox(40, 30, 14)
    new_edge = [e for e in pulled.Edges if near(e.CenterOfMass.z, 14.0)][0]
    old_edge = [e for e in pulled.Edges if near(e.CenterOfMass.z, 0.0)][0]
    check(
        "the pulled face's own edge is no target",
        ds.own_element(box, None, "Edge1", new_edge.CenterOfMass, new_edge) is None,
    )
    check(
        "an edge the part had is",
        ds.own_element(box, None, "Edge1", old_edge.CenterOfMass, old_edge) is not None,
    )


CASES = [case_snap]


def main():
    wanted = [w for w in os.environ.get("FISSION180_CASES", "").split(",") if w]
    for case in CASES:
        name = case.__name__[len("case_") :]
        if wanted and name not in wanted:
            continue
        try:
            case()
        except Exception:
            check("%s ran" % name, False, traceback.format_exc())
        for doc in list(App.listDocuments()):
            App.closeDocument(doc)
    print("modify parity done %d" % _checks["n"], flush=True)
