# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sketch > Project / Include > Spun Profile (fission180/sketch_spun.py), in real FreeCAD without a
window. Run by Fission180Tests/unit/test_spun_profile_freecad.py. Prints "spun OK|BAD <what>" per
check and "spun done <n>" at the end. Everything is worked out by hand.

1 A block 20 x 10 x 30 round the Z axis, a sketch on XZ of the same body: it sweeps a cylinder of
  radius sqrt(10^2 + 5^2); the profile is closed: revolved it is that cylinder.
2 A cross hole of 4 through its middle: a ball of radius 2 on the axis is never filled.
3 The block made 40 high, then a boss on top: the curves follow, more of them.
4 Flip; a coarser tolerance; a tilted bar (a hyperbola) within its tolerance.
5 A round part (a turned step and a ball end): its own section, exactly.
6 A body of another component, moved later: stays; made larger: follows.
7 What cannot be: an axis across the plane, a line of the sketch itself, a curved edge.
8 Saved and opened: still follows. The time it takes on a part with many holes.
9 The sketch's own body moved and turned, in a component that is too: the profile lies in the sketch's plane, on the
  axis, there too; a part in another body, seen from there; the body moved afterwards.
10 A design saved by a program that drew it too far off there, with an Extrude, a Fillet and a Hole on it: all stays.
"""

import math
import os
import tempfile

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock

V = App.Vector
_count = [0]
XZ = App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), 90))


def check(what, ok, detail=""):
    _count[0] += 1
    print("spun %s %s %s" % ("OK" if ok else "BAD", what, "" if ok else detail))


def near(a, b, tol=1e-5):
    return abs(a - b) <= tol * max(1.0, abs(b))


def block(doc, body, w, d, h):
    from fission180 import extrude

    sk = doc.addObject("Sketcher::SketchObject", "Base")
    body.addObject(sk)
    p = [V(-w / 2, -d / 2), V(w / 2, -d / 2), V(w / 2, d / 2), V(-w / 2, d / 2)]
    for k in range(4):
        sk.addGeometry(Part.LineSegment(p[k], p[(k + 1) % 4]))
    doc.recompute()
    made = extrude.make(body, [(sk, "")], {"distance": h})
    doc.recompute()
    return sk, made


def sketch_on_xz(doc, body=None):
    sk = doc.addObject("Sketcher::SketchObject", "Front")
    if body is not None:
        body.addObject(sk)
    sk.Placement = XZ
    doc.recompute()
    return sk


def helper(sketch):
    from fission180 import sketch_spun

    return next(o for o, _s in sketch.ExternalGeometry if sketch_spun.is_spun(o))


def swept(sketch):
    """The volume of the sketch's profile revolved about Z."""
    faces = helper(sketch).Shape.Faces
    return sum(f.revolve(V(0, 0, 0), V(0, 0, 1), 360).Volume for f in faces)


def curves(sketch):
    return len(sketch.ExternalGeo) - 2


def z_axis(body):
    return next(o for o in body.Origin.OriginFeatures if o.Name.startswith("Z_Axis"))


def _older(what, moved_later=False, higher=False):
    """A design as a program before 2026-12-30 saved it, opened: the outline in a moved body with the body's place in it
    once too often, an Extrude, a Fillet and a Hole on it, and nothing noted of that."""
    from fission180 import components, extrude, fillet_core, fillet_sets, hole, sketch_spun as spun

    home = App.Placement(V(40, -15, 8), App.Rotation(V(1, 2, 3), 50))
    doc = App.newDocument("Older")
    comp = components.new_component(doc, "Comp")
    body = components.new_body_in(doc, comp)
    _sk, base = block(doc, body, 20, 10, 30)
    body.Placement = home
    front = sketch_on_xz(doc, body)
    spun.make(front, [base], (z_axis(body), ""))
    setattr(helper(front), spun.DRAWN_AT, home)
    helper(front).touch()
    doc.recompute()
    extrude.make(body, [(front, "")], {"operation": "new_body", "distance": 6})
    doc.recompute()
    made = next(o for o in reversed(doc.Objects) if o.TypeId == "PartDesign::Body" and o.Tip is not None)
    spec, row = fillet_core.default_spec("fillet"), fillet_core.new_set("fillet")
    row["count"], row["radius"], spec["sets"] = 1, 1.0, [row]
    fillet_sets.make(made, made.Tip, spec, ["Edge1"])
    doc.recompute()
    number, face = max(enumerate(made.Tip.Shape.Faces, 1), key=lambda one: one[1].Area)
    options = {"diameter": 3.0, "extent": "distance", "depth": 4.0}
    hole.make_single(made, made.Tip, "Face%d" % number, face.CenterOfMass, options)
    doc.recompute()
    helper(front).removeProperty(spun.DRAWN_AT)
    if moved_later:
        body.Placement = App.Placement(V(-30, 5, 60), App.Rotation(V(3, 1, 0), 70))
    names = front.Name, base.Name, made.Name
    path = os.path.join(tempfile.mkdtemp(), "older.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    return (doc,) + tuple(doc.getObject(n) for n in names)


def ten():
    from fission180 import components, extrude, instances, sketch_spun as spun, timeline_ops

    def state(front, made):
        return points(helper(front).Shape), points(made.Shape), made.isValid() and all(o.isValid() for o in made.Group)

    for what, later in (("", False), (", the body moved after its last compute", True)):
        doc, front, base, made = _older(what, later)
        was = state(front, made)
        holed = len(made.Tip.BaseFeature.Shape.Faces) < len(made.Shape.Faces)
        far = min(math.dist(p, q) for p in was[0] for q in points(base.Shape))
        check("10 an older design%s: the outline is far off" % what, holed and was[2] and far > 5, (holed, was[2], far))
        for time in ("computed", "computed again"):
            for obj in doc.Objects:
                obj.touch()
            doc.recompute()
            now = state(front, made)
            off = [max(math.dist(p, q) for p, q in zip(a, b)) for a, b in zip(now[:2], was[:2])]
            same = now[2] and [len(a) for a in now[:2]] == [len(a) for a in was[:2]]
            check("10 an older design%s, %s: all stays" % (what, time), same and max(off) < 1e-4, (now[2], off))
            told = timeline_ops.problem(front)
            check("10 ... and the timeline says so", told == ("warning", spun.DRAWN_TEXT), told)
        App.closeDocument(doc.Name)

    # the block made higher is the first that happens after opening: the outline is higher, and still where it was
    doc, front, base, made = _older("")
    low = helper(front).Shape.Vertexes[0].Point, helper(front).Shape.Area
    profiles, options = extrude.read(base)
    extrude.update(base, profiles, dict(options, distance=40))
    doc.recompute()
    shape = helper(front).Shape
    near_it = min((v.Point - low[0]).Length for v in shape.Vertexes)
    check("10 made higher first: higher, in its old place", near(shape.Area, low[1] * 4 / 3) and near_it < 11, near_it)

    def noted():
        return [getattr(o, spun.DRAWN_AT).Base.Length > 1 for o in doc.Objects if spun.is_spun(o)]

    copy = instances.paste_new(components.component_of(base))
    doc.recompute()
    check("10 pasted as a new component: noted there too", noted() == [True, True] and copy is not None, noted())
    body = components.body_of(base)
    fresh = sketch_on_xz(doc, body)
    spun.make(fresh, [base], (z_axis(body), ""))
    got = points(helper(fresh).Shape)
    want = sorted((round(x, 5), 0.0, z) for x in (0.0, math.sqrt(125)) for z in (0.0, 40.0))
    check("10 a new one in such a design is right", got == want and noted().count(False) == 1, got)
    check("10 ... and nothing is said of it", timeline_ops.problem(fresh) == ("", ""), timeline_ops.problem(fresh))
    App.closeDocument(doc.Name)


def main():
    import traceback

    for step in (one_to_four, five, six, seven, eight, nine, ten):
        try:
            step()
        except Exception:
            check("a step ended early", False, traceback.format_exc().replace("\n", " / "))
    print("spun done %d" % _count[0])


def one_to_four():
    from fission180 import extrude, sketch_spun as spun, timeline_ops

    doc = App.newDocument("Spun")
    body = doc.addObject("PartDesign::Body", "Block")
    _sk, base = block(doc, body, 20, 10, 30)
    front = sketch_on_xz(doc, body)
    r2 = 125.0
    added = spun.make(front, [base], (z_axis(body), ""))
    check("1 four curves", added == 4 and curves(front) == 4, added)
    check("1 a cylinder", near(swept(front), math.pi * r2 * 30), swept(front))
    box = helper(front).Shape.BoundBox
    check("1 in the plane, on one side", near(box.XMax, math.sqrt(r2)) and abs(box.XMin) < 1e-6 and box.YLength < 1e-6, box)
    check("1 the timeline says nothing", timeline_ops.problem(front) == ("", ""), timeline_ops.problem(front))
    check("1 valid", front.isValid() and body.isValid() and helper(front) in body.Group)

    cut = doc.addObject("Sketcher::SketchObject", "Hole")  # along y
    body.insertObject(cut, front, False)
    cut.Placement = XZ
    cut.addGeometry(Part.Circle(V(0, 15), V(0, 0, 1), 2))
    doc.recompute()
    hole = extrude.make(body, [(cut, "")], {"distance": 20, "operation": "cut", "direction": "symmetric"})
    doc.recompute()
    later = sketch_on_xz(doc, body)
    spun.make(later, [hole], (z_axis(body), ""))
    ball = 4.0 / 3.0 * math.pi * 8
    check("2 a hollow ball on the axis", near(swept(later), math.pi * r2 * 30 - ball, 1e-4),
          (swept(later), math.pi * r2 * 30 - ball, hole.Shape.Volume))

    profiles, options = extrude.read(base)
    base = extrude.update(base, profiles, dict(options, distance=40))
    doc.recompute()
    check("3 made 40 high", near(swept(front), math.pi * r2 * 40), swept(front))
    before = curves(front)
    sk = profiles[0][0]
    sk.addGeometry(Part.LineSegment(V(-3, 12), V(3, 12)))
    for a, b in (((3, 12), (3, 14)), ((3, 14), (-3, 14)), ((-3, 14), (-3, 12))):
        sk.addGeometry(Part.LineSegment(V(*a), V(*b)))
    doc.recompute()
    extrude.update(base, [(sk, "")], extrude.read(base)[1])
    doc.recompute()
    # a second bar beside the block, y 12..14, x -3..3: it sweeps r 12 .. sqrt(9 + 196)
    want = math.pi * 40 * (r2 + 205 - 144)
    check("3 a bar beside it: two rings", near(swept(front), want), (swept(front), want))
    again = sketch_on_xz(doc, body)
    added = spun.make(again, [base], (z_axis(body), ""))
    check("3 made with two areas: both come", added == 8 and before == 4, added)
    App.closeDocument(doc.Name)

    doc = App.newDocument("Tilt")
    body = doc.addObject("PartDesign::Body", "Bar")
    _sk, base = block(doc, body, 4, 4, 60)
    tilted = doc.addObject("Part::Box", "Tilted")
    tilted.Length, tilted.Width, tilted.Height = 4, 4, 60
    tilted.Placement = App.Placement(V(10, -2, 0), App.Rotation(V(1, 0, 0), 30))
    doc.recompute()
    front = sketch_on_xz(doc, body)
    spun.make(front, [base], (z_axis(body), ""), 0.01, True)
    check("4 Flip: the other side", abs(helper(front).Shape.BoundBox.XMax) < 1e-6, helper(front).Shape.BoundBox)
    for tolerance in (0.1, 0.01):
        flat = spun.compute([tilted.Shape], (V(0, 0, 0), V(0, 0, 1)), XZ, tolerance)
        worst = 0.0
        for k in range(1, 40):
            z = 50.0 * k / 40
            # its nearest side to the axis stands at x 10, crossing y 0: the bore is 10 there
            line = Part.LineSegment(V(0, 0, z), V(80, 0, z)).toShape()
            found = flat.common(line)
            if not found.Edges:
                continue
            got = max(v.X for v in found.Vertexes)
            section = tilted.Shape.slice(V(0, 0, 1), z)
            real = max(math.hypot(v.X, v.Y) for w in section for v in w.Vertexes)
            worst = max(worst, abs(got - real))
        check("4 a tilted bar within %g" % tolerance, worst <= tolerance * 1.5 and flat.isValid(), worst)
        print("spun curves at %g: %d" % (tolerance, len(flat.Edges)))
    App.closeDocument(doc.Name)


def five():
    from fission180 import sketch_spun as spun

    low = Part.makeCylinder(12, 10)
    neck = Part.makeCylinder(5, 20, V(0, 0, 10))
    ball = Part.makeSphere(8, V(0, 0, 35))
    part = low.fuse(neck).fuse(ball).removeSplitter()
    face = spun.compute([part], (V(0, 0, 3), V(0, 0, 1)), XZ)
    turned = face.revolve(V(0, 0, 0), V(0, 0, 1), 360).Volume
    check("5 a turned part is its own profile", near(turned, part.Volume, 1e-5), (turned, part.Volume))
    check("5 lines and one arc", sorted(e.Curve.TypeId for e in face.Edges).count("Part::GeomCircle") == 1
          and len(face.Edges) <= 9, [e.Curve.TypeId for e in face.Edges])
    cone = Part.makeCone(10, 3, 15).cut(Part.makeCone(6, 1, 15))
    face = spun.compute([cone], (V(0, 0, 0), V(0, 0, 1)), XZ)
    turned = face.revolve(V(0, 0, 0), V(0, 0, 1), 360).Volume
    check("5 a hollow cone", near(turned, cone.Volume, 1e-6) and len(face.Edges) == 4, (turned, cone.Volume, len(face.Edges)))


def six():
    from fission180 import components, extrude, sketch_spun as spun

    doc = App.newDocument("Other")
    comp = components.new_component(doc, "Comp")
    comp.Placement.Base = V(0, 0, 7)
    body = components.new_body_in(doc, comp)
    _sk, base = block(doc, body, 20, 10, 30)
    mine = doc.addObject("PartDesign::Body", "Mine")
    front = sketch_on_xz(doc, mine)
    spun.make(front, [base], (z_axis(mine), ""))
    z = lambda: (round(helper(front).Shape.BoundBox.ZMin, 5), round(helper(front).Shape.BoundBox.ZMax, 5))
    check("6 where the component stands", z() == (7, 37), z())
    comp.Placement.Base = V(40, 0, 0)
    helper(front).touch()
    doc.recompute()
    check("6 the component moved: the same", z() == (7, 37), z())
    profiles, options = extrude.read(base)
    extrude.update(base, profiles, dict(options, distance=12))
    doc.recompute()
    check("6 made lower: follows", z() == (7, 19), z())
    App.closeDocument(doc.Name)


def seven():
    from fission180 import sketch_spun as spun

    doc = App.newDocument("Refused")
    body = doc.addObject("PartDesign::Body", "Block")
    _sk, base = block(doc, body, 20, 10, 30)
    front = sketch_on_xz(doc, body)
    front.addGeometry(Part.LineSegment(V(0, 0), V(0, 10)))
    doc.recompute()
    y = next(o for o in body.Origin.OriginFeatures if o.Name.startswith("Y_Axis"))
    before = len(doc.Objects)
    for what, axis, words in (
        ("an axis across the plane", (y, ""), "along the sketch plane"),
        ("a line of the sketch itself", (front, "Edge1"), "this sketch itself"),
        ("a flat face", (base, "Face1"), "straight edge"),
        ("no axis", None, "pick the axis"),
    ):
        try:
            spun.make(front, [base], axis)
            check("7 refused: " + what, False)
        except ValueError as exc:
            check("7 refused: " + what, words in str(exc) and len(doc.Objects) == before, exc)
    App.closeDocument(doc.Name)


def points(shape):
    return sorted(tuple(round(c, 5) + 0.0 for c in v.Point) for v in shape.Vertexes)


def drawn(sketch):
    """The corners the profile's curves have in the sketch."""
    ends = [p for geo in sketch.ExternalGeo[2:] for p in (geo.StartPoint, geo.EndPoint)]
    return sorted({(round(p.x, 5) + 0.0, round(p.y, 5) + 0.0) for p in ends})


def nine():
    from fission180 import components, sketch_spun as spun

    far, turn = V(40, -15, 8), App.Rotation(V(1, 2, 3), 50)
    r = math.sqrt(125)
    corners = sorted((round(x, 5), 0.0, z) for x in (0.0, r) for z in (0.0, 30.0))
    for what, moved, place in (
        ("moved", App.Placement(), App.Placement(far, App.Rotation())),
        ("moved and turned", App.Placement(), App.Placement(far, turn)),
        ("in a component that is too", App.Placement(V(3, 5, -7), App.Rotation(V(3, 1, 0), 70)), App.Placement(far, turn)),
    ):
        doc = App.newDocument("Moved")
        comp = components.new_component(doc, "Comp")
        body = components.new_body_in(doc, comp)
        _sk, base = block(doc, body, 20, 10, 30)
        comp.Placement, body.Placement = moved, place
        doc.recompute()
        front = sketch_on_xz(doc, body)
        spun.make(front, [base], (z_axis(body), ""))
        got = points(helper(front).Shape)
        check("9 its own body, %s: where the block is" % what, got == corners, (got, corners))
        flat = [(x, z) for x, _y, z in corners]
        check("9 ... and so are the sketch's curves", drawn(front) == flat, (drawn(front), flat))
        helper(front).touch()
        doc.recompute()
        check("9 ... after the next recompute too", points(helper(front).Shape) == corners, points(helper(front).Shape))
        App.closeDocument(doc.Name)

    # A block in the middle of the design, and the body beside it, a quarter turned about its Z axis: seen from there the
    # block (10 wide, 6 deep) is 40 away along the body's Y axis, so it sweeps radius 37 .. sqrt(43^2 + 5^2).
    doc = App.newDocument("Beside")
    other = doc.addObject("PartDesign::Body", "Other")
    _sk, base = block(doc, other, 6, 10, 20)
    mine = doc.addObject("PartDesign::Body", "Mine")
    mine.Placement = App.Placement(V(40, 0, 0), App.Rotation(V(0, 0, 1), 90))
    front = sketch_on_xz(doc, mine)
    spun.make(front, [base], (z_axis(mine), ""))
    r1, r2 = 37.0, math.sqrt(43**2 + 5**2)

    def right():
        got = points(helper(front).Shape)
        want = sorted((round(x, 5), 0.0, z) for x in (r1, r2) for z in (0.0, 20.0))
        return got == want, (got, want)

    check("9 a part of another body, seen from the sketch's", *right())
    here = App.Placement(mine.Placement)
    mine.Placement = App.Placement(V(0, 90, 4), App.Rotation(V(1, 0, 0), 30))
    helper(front).touch()
    doc.recompute()
    check("9 the sketch's body moved later: the curves stay in it", *right())
    mine.Placement = here
    App.closeDocument(doc.Name)


def eight():
    from fission180 import extrude, sketch_spun as spun

    doc = App.newDocument("Saved")
    body = doc.addObject("PartDesign::Body", "Block")
    _sk, base = block(doc, body, 20, 10, 30)
    front = sketch_on_xz(doc, body)
    spun.make(front, [base], (z_axis(body), ""))
    path = os.path.join(tempfile.mkdtemp(), "spun.FCStd")
    names = base.Name, front.Name
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    base, front = (doc.getObject(n) for n in names)
    profiles, options = extrude.read(base)
    extrude.update(base, profiles, dict(options, distance=12))
    doc.recompute()
    check("8 saved, opened, changed", near(swept(front), math.pi * 125 * 12), swept(front))
    top = doc.addObject("Sketcher::SketchObject", "Top")
    doc.recompute()
    spun.make(top, [base], (top, "H_Axis"))
    box = helper(top).Shape.BoundBox
    # about X: 20 long, the far corners at y 5, z 12
    check("8 about the sketch's own axis", near(box.XLength, 20) and near(box.YLength, 13), box)
    App.closeDocument(doc.Name)

    plate = Part.makeBox(80, 80, 30, V(-40, -40, 0))
    for i in range(6):
        for j in range(6):
            plate = plate.cut(Part.makeCylinder(3, 40, V(-33 + 13 * i, -33 + 13 * j, -5)))
    for k in range(6):
        plate = plate.cut(Part.makeCylinder(2, 100, V(-50, -30 + 12 * k, 15), V(1, 0, 0)))
    start = work_clock.start()
    face = spun.compute([plate], (V(0, 0, 0), V(0, 0, 1)), XZ)
    took = work_clock.since(start)
    print("spun seconds with 42 holes: %.2f, %d curves" % (took, len(face.Edges)))
    check("8 many holes: no more than a while", took < 40, took)
