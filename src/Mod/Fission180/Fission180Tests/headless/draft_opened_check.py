# SPDX-License-Identifier: LGPL-2.1-or-later
"""The steps behind the draft of a free-form wall with a hole in it, in a design that was saved before such a wall was
drafted as a whole band (draft_walls._whole: the draft then has other faces, with other numbers). Real FreeCAD, no
window; Fission180Tests/unit/test_draft_walls_freecad.py runs it. Opening the design computes nothing; after a change
further up, what stands on the draft (a chamfer, a fillet, a sketch with a projected edge, a hole, a joint, a colour on
one face) sits where it sits in the same design made anew at the changed size. Prints "draft opened BAD <what>" for
every failed check and "draft opened done <n>" at the end."""

import os
import tempfile
import traceback

import FreeCAD as App
import Part
import Sketcher

from fission180 import appearance, doc_epoch, draft_walls, drafting, hole, joints, picks

V = App.Vector
FRONT = ((-15, 0), (-7, -5), (3, -3), (9, -8), (15, 0))
LOOK = {"name": "Red", "color": [1.0, 0.0, 0.0]}
_DONE = [0]


def check(what, good, found=""):
    _DONE[0] += 1
    print("\n[Fission 180] draft opened %s %s %s" % ("ok" if good else "BAD", what, "" if good else found), flush=True)


def _outline(sketch, cut):
    """The block's outline: one free-form side, and with `cut` a corner cut off (the faces get other numbers)."""
    curve = Part.BSplineCurve()
    curve.interpolate([V(x, y, 0) for x, y in FRONT])
    corners = [V(15, 0, 0), V(15, 20, 0)] + ([V(-10, 20, 0), V(-15, 16, 0)] if cut else [V(-15, 20, 0)]) + [V(-15, 0, 0)]
    sketch.Geometry = [curve] + [Part.LineSegment(a, b) for a, b in zip(corners, corners[1:])]


def _face(shape, normal, at):
    """The flat face with this outward normal in whose plane the point lies."""
    for i, face in enumerate(shape.Faces, 1):
        if face.Surface.TypeId == "Part::GeomPlane" and (face.normalAt(0, 0) - normal).Length < 1e-6:
            if abs((face.CenterOfMass - at).dot(normal)) < 1e-6:
                return "Face%d" % i
    raise ValueError("no face there")


def _edge(shape, point):
    """The edge this point lies on, away from its ends."""
    at = Part.Vertex(point)
    return min(range(len(shape.Edges)), key=lambda i: shape.Edges[i].distToShape(at)[0]) + 1


def build(angle, height, cut, work):
    """The design: a block with a free-form side, `work` cuts holes in that side; the side drafted, then the steps on it."""
    doc = App.newDocument("DraftOpened")
    body = doc.addObject("PartDesign::Body", "Body")
    outline = body.newObject("Sketcher::SketchObject", "Outline")
    _outline(outline, cut)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = outline, height
    doc.recompute()
    base = work(doc, body, pad)
    doc.recompute()
    wall = [
        "Face%d" % i
        for i, f in enumerate(base.Shape.Faces, 1)
        if draft_walls.is_wall(f, V(0, 0, 1)) and draft_walls.kind(f) not in ("Plane", "Cylinder")
    ]
    plane = next(o for o in body.Origin.OriginFeatures if "XY" in o.Name)
    draft = drafting.make(body, base, (plane, ""), wall, {"angle": angle}, own=True)
    draft.Label = "Draft"
    doc.recompute()
    shape = draft.Shape
    chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
    chamfer.Base = (draft, ["Edge%d" % _edge(shape, V(3, 20, height))])
    chamfer.Size = 1.5
    doc.recompute()
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (chamfer, ["Edge%d" % _edge(chamfer.Shape, V(15, 20, 0.4 * height))])
    fillet.Radius = 2
    doc.recompute()
    sketch = body.newObject("Sketcher::SketchObject", "Top")
    sketch.AttachmentSupport = (draft, [_face(shape, V(0, 0, 1), V(0, 0, height))])
    sketch.MapMode = "FlatFace"
    doc.recompute()
    sketch.addExternal(draft.Name, "Edge%d" % _edge(shape, V(15, 14, height)))
    sketch.addGeometry(Part.Circle(V(9, 12, 0), V(0, 0, 1), 1.5), False)
    sketch.addConstraint(Sketcher.Constraint("Distance", 0, 3, -3, 6.0))
    doc.recompute()
    pocket = body.newObject("PartDesign::Pocket", "Pocket")
    pocket.Profile, pocket.Length = sketch, 2
    doc.recompute()
    drilled = hole.make_single(body, pocket, _face(pocket.Shape, V(1, 0, 0), V(15, 0, 0)), V(15, 10, 0.5 * height), {"diameter": 2.0})
    doc.recompute()
    other = doc.addObject("Part::Box", "Other")
    other.Placement.Base = V(60, 0, 0)
    doc.recompute()
    first = joints.Pick(other, other, "Face6")
    second = joints.Pick(body, body, _face(body.Shape, V(0, 0, -1), V(0, 0, 0)))
    joint = joints.create_joint(doc, "rigid", first, joints.snap_candidates(first)[0], second, joints.snap_candidates(second)[0])
    joints.align(joint, first=True)
    joints.follow_geometry(doc)  # (it notes where the joint sits, as the program does)
    appearance.set_faces(body, draft, [_face(shape, V(-1, 0, 0), V(-15, 0, 0))], LOOK)
    doc.recompute()
    assert body.Tip.Name == drilled.Name, body.Tip.Name
    return doc


def _pocketed(doc, body, x, z, kind):
    """A hole along y through the free-form side."""
    sketch = body.newObject("Sketcher::SketchObject", "Bore")
    sketch.AttachmentSupport = (next(o for o in body.Origin.OriginFeatures if "XZ" in o.Name), [""])
    sketch.MapMode = "FlatFace"
    if kind == "round":
        sketch.addGeometry(Part.Circle(V(x, z, 0), V(0, 0, 1), 2), False)
    else:
        corners = [V(x, z, 0), V(x + 4, z, 0), V(x + 4, z + 30, 0), V(x, z + 30, 0)]
        for a, b in zip(corners, corners[1:] + corners[:1]):
            sketch.addGeometry(Part.LineSegment(a, b), False)
    cut = body.newObject("PartDesign::Pocket", "Bored")
    cut.Profile, cut.Type, cut.Midplane, cut.Length = sketch, "Length", True, 30
    return cut


def bore(doc, body, _pad):
    return _pocketed(doc, body, -4, 5, "round")


def notch(doc, body, _pad):
    return _pocketed(doc, body, -9, 6, "square")


def places(doc):
    """{what: where it is} of all that stands on the draft."""
    def edge(step):
        base, names = step.Base
        return base.Shape.getElement(names[0].lstrip("?")).CenterOfMass

    body, sketch = doc.getObject("Body"), doc.getObject("Top")
    support, names = sketch.AttachmentSupport[0]
    face = support.Shape.getElement(names[0].lstrip("?"))
    projected = sketch.ExternalGeo[2]
    ends = sorted((sketch.Placement.multVec(p) for p in (projected.StartPoint, projected.EndPoint)), key=tuple)
    looks = appearance.face_looks(body.Tip.Shape, appearance.get(body))
    painted = [f for f, look in zip(body.Tip.Shape.Faces, looks) if look]
    drilled = next(o for o in doc.Objects if o.TypeId == "PartDesign::Hole")
    found = {
        "the chamfer": edge(doc.getObject("Chamfer")),
        "the fillet": edge(doc.getObject("Fillet")),
        "the sketch's face": V(0, 0, face.CenterOfMass.z),
        "the sketch's circle": sketch.Placement.multVec(sketch.Geometry[0].Center),
        "the projected edge": ends[0],
        "its other end": ends[1],
        "the hole": drilled.Profile[0].Placement.Base,
        "the joined part": doc.getObject("Other").Placement.Base,
        "the coloured face": painted[0].CenterOfMass if len(painted) == 1 else V(len(painted), 1e9, 0),
    }
    return found


def picked(doc):
    step, top = doc.getObject("Chamfer"), doc.getObject("Top")
    return [step.Base[1][0], doc.getObject("Fillet").Base[1][0], top.AttachmentSupport[0][1][0]]


def saved(what, path, angle, work):
    """The design as it was made and saved before (the wall drafted by its slabs): what it was like."""
    broken, collar = draft_walls.broken, draft_walls.COLLAR
    draft_walls.broken, draft_walls.COLLAR = (lambda *_of: []), 1.0  # (a collar round the bore was let through then)
    drafting.forget()
    try:
        doc = build(angle, 10.0, False, work)
        red = [o.Name for o in doc.Objects if "Invalid" in o.State]
        there = places(doc)
        moved = (there["the joined part"] - V(60, 0, 0)).Length > 1
        check("%s: the design is made" % what, not red and moved, (red, there))
        shape = doc.getObject("Draft").Shape
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        return len(shape.Faces), shape.Volume, there
    finally:
        draft_walls.broken, draft_walls.COLLAR = broken, collar
        drafting.forget()


def opened(what, path, was, angle, work, change):
    """The saved design opened and changed: all as in the design made at the changed size from the start.
    Returns if the draft has another number of faces, or what stands on it other names."""
    count, volume, before = was
    drafted, execute = [], drafting.DraftFeature.execute

    def counted(self, obj):
        drafted.append(obj.Name)
        return execute(self, obj)

    drafting.DraftFeature.execute = counted
    try:
        doc = App.openDocument(path)
        shape = doc.getObject("Draft").Shape
        left = [o.Name for o in doc.Objects if "Touched" in o.State or "Invalid" in o.State]
        check("%s: opened, nothing is computed" % what, not drafted and not left, (drafted, left))
        check("%s: opened, the same shape" % what, (len(shape.Faces), shape.Volume) == (count, volume), was)
        here = places(doc)
        check("%s: opened, all in its place" % what, all((here[k] - before[k]).Length < 1e-6 for k in here), here)
        names, height, cut = picked(doc), 10.0, "corner" in change
        if "higher" in change:
            doc.getObject("Pad").Length = height = 12.0
        if cut:
            _outline(doc.getObject("Outline"), True)
        if not change:
            doc.getObject("Draft").touch()
        doc.recompute()
        joints.after_rebuild(doc)  # (as the program does after a change)
        check("%s: then it is drafted anew" % what, drafted)
    finally:
        drafting.DraftFeature.execute = execute
    red = {o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State}
    check("%s: no step is red" % what, not red, red)
    now, other = places(doc), len(doc.getObject("Draft").Shape.Faces) != count or picked(doc) != names
    tip = doc.getObject("Body").Shape
    App.closeDocument(doc.Name)
    anew = build(angle, height, cut, work)
    truth, solid = places(anew), anew.getObject("Body").Shape
    App.closeDocument(anew.Name)
    for thing, place in truth.items():
        check("%s: %s is in its place" % (what, thing), (now[thing] - place).Length < 1e-4, (now[thing], place))
    check("%s: the same part" % what, abs(tip.Volume - solid.Volume) < 1e-3 * solid.Volume, (tip.Volume, solid.Volume))
    return other


def _ran(what, case, *of):
    try:
        return case(what, *of)
    except Exception:
        check("%s: ran" % what, False, " | ".join(traceback.format_exc().split("\n")[-9:]))
        return None


def main():
    picks.install()
    doc_epoch.install()  # (as in the program)
    others = 0
    for made, angle, work in (("a bore", 3.0, bore), ("a bore, outward", -3.0, bore), ("a notch", 3.0, notch)):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "Drafted.FCStd")
            was = _ran(made, saved, path, angle, work)
            for change in ((), ("higher",), ("corner",), ("higher", "corner")) if was else ():
                what = "%s, %s" % (made, " and ".join(change) or "computed again")
                others += bool(_ran(what, opened, path, was, angle, work, change))
    check("the draft does get other faces or numbers", others >= 6, others)
    print("\n[Fission 180] draft opened done %d" % _DONE[0], flush=True)
    os._exit(0)
