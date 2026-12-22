# SPDX-License-Identifier: LGPL-2.1-or-later
"""An extrude edited into another kind while later steps use its faces, in real FreeCAD
without a window, with the keeper the app installs (picks.install()).

Until 2026-12-18 the Extrude dialog refused such an edit: "<extrude> is used by <steps>, and
this change needs a new kind of extrude ... Make a new extrude instead" (a taper on a profile
with holes needs Fission 180's own feature, a Join made a Cut needs FreeCAD's Pocket). Fusion
makes it. Now the new kind of extrude is made, the later steps are moved onto it, and each
face or edge they use is found again for sure (refind.py) or marked lost: that step turns red
and says to pick it again. All in the one undo step of the edit.

  taper     a plate with a square hole, a sketch on its top, a fillet on its top front edge, a
            hole on its bottom face; a 5 degree taper added: the sketch on the new top, the
            fillet on the new top front edge (moved out by the taper), the hole on the bottom;
            every step computes; one undo step, and Undo brings the old extrude back with the
            steps on it
  gone      a square boss joined on a block, a sketch on the boss's front side; the boss made
            a Cut into the block: no face is that front any more (the pocket's walls face the
            other way), so the sketch is red, its face marked lost, not put on another face

The places the steps must have are worked out here from the profile (not read from what
Fission 180 found).

    freecadcmd -c "from Fission180Tests.headless import extrude_kind_change_check as c; c.main()"

Prints "[Fission 180] kind change <case>: ok|FAIL <what> <detail>" and "[Fission 180] kind
change done <checks> <failed>". Fission180Tests/unit/test_extrude_kind_change_freecad.py runs
it.
"""

import math

import FreeCAD as App
import Part

V = App.Vector
TOL = 1e-6
RESULTS = []


def _say(case, ok, what, detail=""):
    RESULTS.append(bool(ok))
    print(
        "[Fission 180] kind change %s: %s %s %s" % (case, "ok" if ok else "FAIL", what, detail),
        flush=True,
    )


def _poly(sk, pts):
    for i in range(len(pts)):
        sk.addGeometry(Part.LineSegment(V(*pts[i]), V(*pts[(i + 1) % len(pts)])))


def _rect(sk, x0, y0, x1, y1):
    _poly(sk, [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)])


def _new(name):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    return doc, body


def _sketch(doc, body, z, make):
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.Placement = App.Placement(V(0, 0, z), App.Rotation())
    make(sk)
    doc.recompute()
    return sk


def _face(shape, test):
    found = [
        "Face%d" % i
        for i, f in enumerate(shape.Faces, 1)
        if f.Surface.TypeId == "Part::GeomPlane" and test(f, f.normalAt(0, 0))
    ]
    return found[0] if len(found) == 1 else None


def _on_sketch(doc, body, feature, face):
    sk = body.newObject("Sketcher::SketchObject", "FaceSketch")
    sk.AttachmentSupport = [(feature, face)]
    sk.MapMode = "FlatFace"
    sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 1.5))
    doc.recompute()
    return sk


def _broken(obj):
    state = list(getattr(obj, "State", []))
    return "Invalid" in state or "Error" in state


def _edit(doc, feature, profile, options):
    """The dialog's edit: one undo step. Returns (new extrude or None, refusal or "")."""
    from fission180 import extrude

    doc.openTransaction("Edit Extrude")
    try:
        new = extrude.build([(profile, "")], options, feature=feature)
        doc.recompute()
    except extrude.ExtrudeError as exc:
        doc.abortTransaction()
        return None, str(exc)
    doc.commitTransaction()
    return new, ""


# -- a taper on a profile with a hole ------------------------------------------------------------
def taper():
    from fission180 import extrude, hole

    case = "taper"
    doc, body = _new("KindChangeTaper")

    def plate(sk):  # 30 x 20 with a 10 x 10 hole: a taper needs Fission 180's own feature
        _rect(sk, -15, -10, 15, 10)
        _rect(sk, -5, -5, 5, 5)

    profile = _sketch(doc, body, 0.0, plate)
    feat = extrude.build([(profile, "")], {"operation": "new_body", "distance": 10})
    doc.recompute()
    shape = feat.Shape
    top = _face(shape, lambda f, n: abs(f.CenterOfMass.z - 10) < TOL and n.z > 0.9)
    bottom = _face(shape, lambda f, n: abs(f.CenterOfMass.z) < TOL and n.z < -0.9)
    edge = [
        "Edge%d" % i
        for i, e in enumerate(shape.Edges, 1)
        if all(abs(v.Point.z - 10) < TOL and abs(v.Point.y + 10) < TOL for v in e.Vertexes)
    ][0]
    on_top = _on_sketch(doc, body, feat, top)
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (feat, [edge])
    fillet.Radius = 1.0
    doc.recompute()
    drilled = hole.make_single(body, feat, bottom, V(10, 5, 0))
    doc.recompute()
    hole_sketch = drilled.Profile[0]
    _say(case, not any(_broken(o) for o in body.Group), "the part before the edit")
    old_name = feat.Name
    undo_before = len(doc.UndoNames)

    new, refused = _edit(
        doc, feat, profile, {"operation": "new_body", "distance": 10, "taper": 5}
    )
    _say(case, new is not None, "the edit is made (it was refused)", refused[:200])
    if new is None:
        return
    _say(case, extrude.is_intersect(new), "a new kind of extrude (Fission 180's own)", new.TypeId)
    broken = [o.Label for o in body.Group if _broken(o)]
    _say(case, not broken, "every step computes", broken)

    out = 10 * math.tan(math.radians(5))  # the outline moves out by this at the top
    nshape = new.Shape
    support = on_top.AttachmentSupport[0]
    f = support[0].Shape.getElement(support[1][0]) if support[0] is new else None
    _say(
        case,
        f is not None and abs(f.CenterOfMass.z - 10) < TOL and f.normalAt(0, 0).z > 0.9,
        "the sketch is on the new top",
        support,
    )
    _say(case, abs(on_top.Placement.Base.z - 10) < TOL, "... at its height", on_top.Placement)
    base = fillet.Base
    e = base[0].Shape.getElement(base[1][0]) if base[0] is new else None
    _say(
        case,
        e is not None
        and all(abs(v.Point.z - 10) < TOL and abs(v.Point.y + 10 + out) < TOL for v in e.Vertexes),
        "the fillet is on the new top front edge (moved out %.4f by the taper)" % out,
        base,
    )
    support = hole_sketch.AttachmentSupport[0]
    f = support[0].Shape.getElement(support[1][0]) if support[0] is new else None
    _say(
        case,
        f is not None and abs(f.CenterOfMass.z) < TOL and f.normalAt(0, 0).z < -0.9,
        "the hole is on the bottom",
        support,
    )
    holes = [
        x for x in body.Shape.Faces
        if x.Surface.TypeId == "Part::GeomCylinder" and abs(x.Surface.Center.x - 10) < 1e-3
    ]
    _say(case, bool(holes), "... and drilled", len(nshape.Faces))

    _say(case, len(doc.UndoNames) == undo_before + 1, "one undo step", doc.UndoNames[:3])
    new_name = new.Name
    doc.undo()
    doc.recompute()
    back = doc.getObject(old_name)
    _say(
        case,
        back is not None and back.TypeId == "PartDesign::Pad" and doc.getObject(new_name) is None,
        "Undo: the old extrude is back",
        [o.Name for o in body.Group],
    )
    _say(
        case,
        back is not None
        and on_top.AttachmentSupport[0][0] is back
        and fillet.Base[0] is back
        and hole_sketch.AttachmentSupport[0][0] is back
        and not any(_broken(o) for o in body.Group),
        "... with the steps on it, every one computing",
        [o.Label for o in body.Group if _broken(o)],
    )
    App.closeDocument(doc.Name)


# -- a Join made a Cut: the face the sketch was on is gone ----------------------------------------
def gone():
    from fission180 import extrude

    case = "gone"
    doc, body = _new("KindChangeGone")
    block = _sketch(doc, body, 0.0, lambda sk: _rect(sk, -15, -10, 15, 10))
    extrude.build([(block, "")], {"operation": "new_body", "distance": 10})
    doc.recompute()
    boss_profile = _sketch(doc, body, 10.0, lambda sk: _rect(sk, -5, -5, 5, 5))
    boss = extrude.build([(boss_profile, "")], {"operation": "join", "distance": 5})
    doc.recompute()
    front = _face(
        boss.Shape,
        lambda f, n: abs(f.CenterOfMass.y + 5) < TOL and n.y < -0.9 and f.CenterOfMass.z > 10,
    )
    side = _on_sketch(doc, body, boss, front)
    _say(case, not _broken(side), "the sketch on the boss's front before the edit", front)

    lay = App.Placement(side.Placement)
    new, refused = _edit(doc, boss, boss_profile, {"operation": "cut", "distance": -5})
    _say(case, new is not None, "the edit is made (it was refused)", refused[:200])
    if new is None:
        return
    support = side.AttachmentSupport[0]
    _say(
        case,
        support[0] is new and all(s.startswith("?") for s in support[1]),
        "the sketch's face is marked lost, not put on another face",
        support,
    )
    # Fusion: a sketch whose face is gone stays where it was, with a warning (sketch_plane.py)
    from fission180 import timeline_ops

    kind, said = timeline_ops.problem(side)
    _say(case, kind == "warning" and "is gone" in said, "the sketch warns in yellow", (kind, said))
    _say(case, side.Placement.isSame(lay, 1e-7), "it stays where it was", side.Placement)
    App.closeDocument(doc.Name)


def main():
    from fission180 import picks

    picks.install()
    for check in (taper, gone):
        try:
            check()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _say(check.__name__, False, "raised", exc)
    print(
        "[Fission 180] kind change done %d %d" % (len(RESULTS), RESULTS.count(False)), flush=True
    )
