# SPDX-License-Identifier: LGPL-2.1-or-later
"""Geometry of the parity round's MODIFY work (2026-12-22), in real FreeCAD without a window: run
by Fission180Tests/unit/test_modify_parity_freecad.py. Every number is worked out by hand.

Prints "modify parity OK|BAD <what>" per check, "modify parity done <n>".
FISSION180_CASES=snap,round runs only the cases with those names."""

import math
import os
import tempfile
import traceback

import FreeCAD as App
import Part

V = App.Vector
_checks = {"n": 0}


def check(what, ok, got=None):
    _checks["n"] += 1
    words = "" if ok else ": %s" % (got,)
    print("modify parity %s %s%s" % ("OK" if ok else "BAD", what, words), flush=True)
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
    check(
        "its middle is at z 20: 10", found and found[1] == "middle" and near(found[0], 10.0), found
    )
    check(
        "the mouse beside the middle: nothing", level(slanted, "Edge1", up, lambda p: False) is None
    )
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
    check(
        "a circle round the axis", near(level(Part.makeCircle(8, V(0, 0, 4)), "Edge1", out)[0], 2.0)
    )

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


# -- placing a primitive (primitives.placing_points) ------------------------------------------------
def case_placing():
    from fission180 import primitives, primitives_core

    doc = App.newDocument("Placing")
    body = doc.addObject("PartDesign::Body", "Body")
    base = doc.addObject("Part::Feature", "Base")
    base.Shape = Part.makeBox(40, 30, 10)
    body.BaseFeature = base
    base.Visibility = False
    doc.recompute()
    spots = primitives.PlacingPoints(doc, App.Placement()).finish()
    on, off = spots.on, [V(*p) for p in spots.off]
    check("the origin first", on[0] == (0.0, 0.0), on[:2])
    # the bottom's 4 corners (one is the origin) and 4 middles; above: 4 + 4 on top and the
    # middles of the 4 upright edges
    check("on the plane: 8 points", len(on) == 8, sorted(on))
    check("a middle on the plane", (20.0, 0.0) in on, sorted(on))
    check("off the plane: 12 points", len(off) == 12, off)
    check("the middle of an upright edge", any((p - V(40, 30, 5)).Length < 1e-9 for p in off), off)
    points = [(0, 0, 0), (10, 0, 0), (10, 0, 50), (3, 4, 9)]
    for known in (points, primitives_core.ray_points(points)):
        got = primitives_core.nearest_to_ray(known, (9, 0, 100), (0, 0, -1), 2)
        check("the two nearest to a line of sight", sorted(got) == [1, 2], got)
    # a body in a component that was moved and turned: where it is, not where it was drawn
    part = doc.addObject("App::Part", "Part")
    part.addObject(body)
    part.Placement = App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 90))
    doc.recompute()
    asked, plain = [], primitives._middle
    primitives._middle = lambda *a: asked.append(1) or plain(*a)
    try:
        moved = primitives.PlacingPoints(doc, App.Placement()).finish()
    finally:
        primitives._middle = plain
    there = any(abs(x - 70) < 1e-9 and abs(y - 40) < 1e-9 for x, y in moved.on)
    check("the corner of a moved component's body", there, sorted(moved.on))
    check("none where it was before", (40.0, 30.0) not in moved.on, sorted(moved.on))
    check(
        "off the plane as well",
        any((V(*p) - V(70, 40, 5)).Length < 1e-9 for p in moved.off),
        moved.off,
    )
    check("its edges are not asked again", not asked, len(asked))


# -- Full Round beyond a straight rib (full_round) -------------------------------------------------
SPANDREL = 1 - math.pi / 4  # a square corner of 1 x 1 less its quarter round
CENTROID = (10 - 3 * math.pi) / (3 * (4 - math.pi))  # of it, from the corner, along each side


def _prism(points, way):
    return Part.Face(Part.makePolygon(points + points[:1])).extrude(way)


def _spandrel(radius, inside):
    """The area between a corner of the angle `inside` and the round that touches both sides."""
    t = radius / math.tan(inside / 2)
    return radius * t - radius * radius * (math.pi - inside) / 2


def _top(shape, z=None):
    found = [
        i
        for i, f in enumerate(shape.Faces, 1)
        if f.Surface.TypeId == "Part::GeomPlane"
        and f.normalAt(0, 0).z > 0.9
        and (z is None or near(f.CenterOfMass.z, z))
    ]
    return "Face%d" % found[0]


def _rounded(what, shape, center, removed, radius, tol=1e-6, faces=None):
    from fission180 import fillet_sets, merge_faces

    try:
        a, b = fillet_sets.side_faces(shape, center)
        got = fillet_sets.full_round(shape, a, center, b, True)
    except Exception as exc:
        return check(what, False, exc)
    gone = shape.Volume - got.Volume
    check("%s: %.4f mm3 off" % (what, removed), near(gone, removed, tol), gone)
    size = fillet_sets.full_round_size(shape, [a, center, b])
    check("%s: radius %g" % (what, radius), near(size, radius), size)
    check("%s: one valid solid" % what, got.isValid() and len(got.Solids) == 1)
    if faces is not None:
        check(
            "%s: %d faces" % (what, faces),
            len(merge_faces.refined(got).Faces) == faces,
            len(merge_faces.refined(got).Faces),
        )
    return got


def case_round():
    pi = math.pi
    up = V(0, 0, 1)
    pair = 2 * SPANDREL * 4  # both corners' section at radius 2
    _rounded(
        "a straight rib", Part.makeBox(40, 4, 20), _top(Part.makeBox(40, 4, 20)), pair * 40, 2.0
    )

    # walls leaning 10 degrees out: the round touches them where the corner's bisectors meet
    lean = math.radians(10)
    d = 20 * math.tan(lean)
    leaning = _prism([V(0, 0, 20), V(0, 4, 20), V(0, 4 + d, 0), V(0, -d, 0)], V(40, 0, 0))
    r = 2 * math.tan((pi / 2 + lean) / 2)
    _rounded("leaning walls", leaning, _top(leaning), 80 * _spandrel(r, pi / 2 + lean), r)

    slant = math.atan2(2, 4)
    tilted = _prism([V(0, 0, 20), V(0, 4, 22), V(0, 4, 0), V(0, 0, 0)], V(40, 0, 0))
    top = "Face%d" % [i for i, f in enumerate(tilted.Faces, 1) if f.normalAt(0, 0).z > 0.7][0]
    both = _spandrel(2, pi / 2 + slant) + _spandrel(2, pi / 2 - slant)
    _rounded("a slanted top", tilted, top, 40 * both, 2.0)

    # a fin 6 wide at one end, 2 at the other, 40 long: everything shrinks towards the point
    # where its planes meet, 60 from the wide end. Balls of radius (3 - x/20) cos b on a line
    fin = _prism([V(0, -3, 0), V(40, -1, 0), V(40, 1, 0), V(0, 3, 0)], V(0, 0, 20))
    c = math.cos(math.atan(1 / 20.0))
    way = V(-60, 0, -3 * c)  # from the point to the ball at the wide end (radius 3 c)
    lean2 = math.asin(3 * c / way.Length)
    steps, area = 20000, 0.0  # the wide end's section: down from the top to the cone
    for i in range(steps):
        y = (i + 0.5) * 3.0 / steps
        # the depth z where the cone's (-60, y, -z) makes its angle with the axis
        lo, hi = 0.0, 3 * c
        for _ in range(40):
            z = (lo + hi) / 2
            p = V(-60, y, -z)
            if p.dot(way) / p.Length / way.Length < math.cos(lean2):
                lo = z
            else:
                hi = z
        area += 2 * lo * 3.0 / steps
    _rounded(
        "a fin that gets thinner",
        fin,
        _top(fin),
        area * 60 / 3 * (1 - (20 / 60.0) ** 3),
        0.0,
        1e-4,
        6,
    )

    def ring(section):  # Pappus: (radius of the wall, its corner's side) pairs, r 2
        return sum(SPANDREL * 4 * (at + side * 2 * CENTROID) for at, side in section)

    rib = Part.makeCylinder(24, 15, V(), up, 90).cut(Part.makeCylinder(20, 15, V(), up, 90))
    walls = ring([(20, 1), (24, -1)])
    got = _rounded("a curved rib", rib, _top(rib), walls * pi / 2, 2.0, faces=6)
    tube = Part.makeCylinder(24, 15).cut(Part.makeCylinder(20, 15))
    _rounded("a ring", tube, _top(tube), walls * 2 * pi, 2.0, faces=4)
    boss = Part.makeCylinder(6, 30, V(22, 0, 0))
    want = rib.fuse(boss).Volume - got.fuse(boss).Volume
    joined = rib.fuse(boss).removeSplitter()
    _rounded("a curved rib that runs into a boss", joined, _top(joined, 15.0), want, 2.0, 1e-5)

    disc = Part.makeCylinder(20, 4)
    side = "Face%d" % [i for i, f in enumerate(disc.Faces, 1) if "Cyl" in f.Surface.TypeId][0]
    _rounded("a disc's rim", disc, side, ring([(20, -1), (20, -1)]) * 2 * pi, 2.0, faces=3)

    def slot(half, height):
        box = Part.makeBox(30, 2 * half, height, V(0, -half, 0))
        ends = [Part.makeCylinder(half, height, V(x, 0, 0)) for x in (0, 30)]
        return box.fuse(ends).removeSplitter()

    link = slot(10, 4)
    side = "Face%d" % [i for i, f in enumerate(link.Faces, 1) if f.normalAt(0, 0).y > 0.99][0]
    _rounded(
        "a slotted link's outside, its four faces together",
        link,
        side,
        pair * 60 + ring([(10, -1), (10, -1)]) * 2 * pi,
        2.0,
    )

    # walls of a ring leaning 10 degrees: the same section turned round (Pappus: its centroid)
    cone = _prism([V(20, 0, 15), V(24, 0, 15), V(24 + d, 0, -5), V(20 - d, 0, -5)], V(0, 1, 0))
    flat = [f for f in cone.Faces if near(f.CenterOfMass.y, 0.0)][0]
    drafted = flat.revolve(V(), up, 360)
    # the two corners lie the same way from the middle radius 22, so their centroids make 22
    _rounded(
        "a drafted ring", drafted, _top(drafted), 2 * _spandrel(r, pi / 2 + lean) * 22 * 2 * pi, r
    )

    turned = rib.copy()
    turned.Placement = App.Placement(V(5, 6, 7), App.Rotation(V(1, 2, 3), 40))
    _rounded("the curved rib turned in space", turned, _top(rib), walls * pi / 2, 2.0)

    # a rib along a spline of one width: each corner's section along its own wall (Pappus)
    c1 = Part.BSplineCurve()
    c1.interpolate([V(0, 0, 0), V(20, 3, 0), V(40, 0, 0)])

    def beside(u):
        t = c1.tangent(u)[0]
        return c1.value(u) + V(-t.y, t.x, 0).normalize() * 3

    a, b = c1.FirstParameter, c1.LastParameter
    c2 = Part.BSplineCurve()
    c2.interpolate([beside(a + (b - a) * i / 60.0) for i in range(61)])
    ends = [Part.makeLine(c1.EndPoint, c2.EndPoint), Part.makeLine(c2.StartPoint, c1.StartPoint)]
    free = Part.Face(Part.Wire([c1.toShape(), ends[0], c2.toShape(), ends[1]])).extrude(V(0, 0, 15))
    bend = c1.tangent(a)[0].getAngle(c1.tangent(b)[0])
    length = c1.length() + c2.length()
    want = SPANDREL * 2.25 * (length + 1.5 * CENTROID * (-bend + bend))
    _rounded("a rib along a spline", free, _top(free), want, 1.5, 1e-4)


def case_round_holes():
    """Holes stay holes; a drafted rib whose four walls lean; a T's top is no rib."""
    lean = math.radians(10)
    rib = Part.makeBox(40, 4, 20)
    drilled = rib.cut(Part.makeCylinder(1, 30, V(20, 2, 5)))
    got = _rounded("a rib with a screw hole", drilled, _top(drilled), _off_rib(1.0), 2.0, 1e-4)
    check("the hole goes on through", got and not got.isInside(V(20, 2, 19.5), 1e-6, True))
    # four walls leaning 10 degrees, 40 x 4 on top, 20 high: at the depth h the rib is
    # 40 + 2 h tan 10 long, so each corner's section grows by its first moment
    d = 20 * math.tan(lean)
    low = [V(-d, -d, 0), V(40 + d, -d, 0), V(40 + d, 4 + d, 0), V(-d, 4 + d, 0)]
    high = [V(0, 0, 20), V(40, 0, 20), V(40, 4, 20), V(0, 4, 20)]
    tapered = Part.makeLoft([Part.makePolygon(p + p[:1]) for p in (low, high)], True, True)
    r = 2 * math.tan((math.pi / 2 + lean) / 2)
    steps, area, moment = 4000, 0.0, 0.0
    deep = r * (1 - math.sin(lean))  # where the wall is touched
    for i in range(steps):
        h = (i + 0.5) * deep / steps
        wall = 2 + h * math.tan(lean)  # from the middle
        width = 2 * (wall - math.sqrt(r * r - (r - h) ** 2)) * deep / steps
        area += width
        moment += width * h
    want = area * 40 + moment * 2 * math.tan(lean)
    _rounded("four leaning walls", tapered, _top(tapered), want, r, 1e-4, 6)


def _off_rib(hole):
    """The straight 4 x 40 rib's round, less what the hole through its middle already took."""
    steps, inside = 20000, 0.0
    for i in range(steps):
        y = (i + 0.5) * hole / steps
        inside += 4 * (2 - math.sqrt(4 - y * y)) * math.sqrt(hole * hole - y * y) * hole / steps
    return 2 * SPANDREL * 4 * 40 - inside


def case_round_refused():
    from fission180 import fillet_core, fillet_sets

    def refused(what, shape, center, words):
        try:
            fillet_sets.side_faces(shape, center)
            check(what, False, "taken")
        except fillet_core.SetError as exc:
            check(what, words in str(exc), exc)

    plate = Part.makeBox(40, 30, 10)
    refused("a plate's top", plate, _top(plate), "lower than the round needs")
    widening = _prism([V(0, 0, 0), V(40, 0, 0), V(40, 6, 0)], V(0, 0, 20))
    tee = Part.makeBox(40, 8, 10, V(0, 22, 0)).fuse(Part.makeBox(4, 22, 10, V(18, 0, 0)))
    tee = tee.removeSplitter()
    refused("the top of a T", tee, _top(tee), "side faces")
    ball = Part.makeSphere(10)
    refused("a ball", ball, "Face1", "cannot follow")
    check("a wedge that runs to a point does not crash", _no_crash(widening, _top(widening)))


def _no_crash(shape, center):
    from fission180 import fillet_core, fillet_sets

    try:
        fillet_sets.side_faces(shape, center)
    except fillet_core.SetError:
        pass
    return True


def case_round_old():
    """A design saved before keeps its one face: the settings without "chain"."""
    from fission180 import fillet_core

    old = '{"kind": "fillet", "mode": "full_round", "sets": [{"count": 3}]}'
    check("an old step: the face alone", fillet_core.loads(old)["sets"][0]["chain"] is False)
    new = fillet_core.new_set("fillet", "full_round")
    check("a new step: its smooth neighbours too", new["chain"] is True)


# -- a Variable round's sizes from parameters (fillet_sets) -----------------------------------------
def _radius_across(shape, x):
    """The radius of the round on the box's top front edge at x: how far down it starts there."""
    cut = shape.slice(V(1, 0, 0), x)
    low = max(v.Point.z for w in cut for v in w.Vertexes if abs(v.Point.y) < 1e-6)
    return 20 - low


def case_variable():
    from fission180 import fillet_core as core, fillet_sets, parameters, preview

    doc = App.newDocument("Variable")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 30, 20
    doc.recompute()
    parameters.add_user(doc, "r", "mm", "3", "")
    parameters.add_user(doc, "place", "", "0.5", "")
    edge = [
        "Edge%d" % i
        for i, e in enumerate(box.Shape.Edges, 1)
        if (e.CenterOfMass - V(20, 0, 20)).Length < 1e-6
    ]
    spec = core.default_spec("fillet")
    row = spec["sets"][0]
    row.update(radius_type="variable", start=1.0, end=2.0, points=[[0.5, 3.0]], count=1)
    step = fillet_sets.make(body, box, spec, edge)
    doc.recompute()
    for prop in ("StartRadius1", "EndRadius1", "PointRadius1_1", "PointPosition1_1"):
        check("a size of the step: %s" % prop, prop in step.PropertiesList)
    check("the middle is 3", near(_radius_across(step.Shape, 20), 3.0, 1e-3), None)
    # the edge may start at either end of the box
    first = 0.01 if near(_radius_across(step.Shape, 0.01), 1.0, 1e-2) else 39.99
    preview.set_formula(step, "PointRadius1_1", "r + 1")
    preview.set_formula(step, "StartRadius1", "r / 2")
    preview.set_formula(step, "PointPosition1_1", "place")
    doc.recompute()
    check("a point's radius from a formula: 4", near(_radius_across(step.Shape, 20), 4.0, 1e-3))
    got = _radius_across(step.Shape, first)
    check("the start radius from a formula: 1.5", near(got, 1.5, 1e-2), got)
    names = dict(parameters._props_of(step))
    check(
        "Change Parameters lists it", names.get("PointRadius1_1") == "Set 1 Point 1 Radius", names
    )
    read = fillet_sets.read_spec(step)["sets"][0]
    check(
        "the settings read the values",
        near(read["start"], 1.5) and near(read["points"][0][1], 4.0),
        read,
    )
    doc.saveAs(os.path.join(tempfile.mkdtemp(), "v.FCStd"))
    name, path = doc.Name, doc.FileName
    App.closeDocument(name)
    doc = App.openDocument(path)
    step = [o for o in doc.Objects if getattr(o, "Fission180Type", "") == "FilletSets"][0]
    text = preview.formula_of(step, "PointRadius1_1")
    parameters.set_user(doc, "r", "2")
    doc.recompute()
    got = _radius_across(step.Shape, 20)
    check("the parameter changed: 3", near(got, 3.0, 1e-3), got)
    check("a formula is there after opening", text.startswith("r + 1"), text)

    moved = core.moved_formulas(
        {(0, "pt0"): "a", (0, "at1"): "b", (1, "pt0"): "c"}, 0, [None, 0, 1]
    )
    check(
        "formulas move with their points",
        moved == {(0, "pt1"): "a", (0, "at2"): "b", (1, "pt0"): "c"},
        moved,
    )
    gone = core.moved_formulas({(0, "pt0"): "a", (0, "pt1"): "b"}, 0, [1])
    check("a point taken away takes its formula", gone == {(0, "pt0"): "b"}, gone)


# -- pipe threads cut for real (hole.apply, Taper Tapped + Modeled) -----------------------------------
def _crests(shape, x, y, top, deep):
    """[(depth, radius)] of points of the thread on the section through the axis, +x side."""
    found = []
    for wire in shape.slice(V(0, 1, 0), y):
        for p in [p for edge in wire.Edges for p in edge.discretize(9)]:
            if 0 < p.x - x < x * 0.98 and top - deep + 0.05 < p.z < top - 0.05:
                found.append((top - p.z, p.x - x))
    return found


def _pipe_hole(kind, size, **more):
    from fission180 import hole, hole_tables

    taper = hole_tables.taper_thread(kind, size)
    doc = App.newDocument("Pipe")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    side = 2.4 * taper.major
    box.Length = box.Width = side
    box.Height = 30
    doc.recompute()
    options = dict(
        tap_type="taper", taper_kind=kind, taper_size=size, modeled=True, drill_point="flat"
    )
    options.update(more)
    top = _top(box.Shape)
    made = hole.make_single(body, box, top, V(side / 2, side / 2, 30), options)
    doc.recompute()
    return doc, made, taper, side / 2


def case_pipe():
    from fission180 import fillet_sets, hole, hole_heads, hole_tables

    hole_heads.install()  # (Init.py does in the app: watches the holes of opened designs)
    # ASME B1.20.1, 1/8-27: E1 = 0.37360 in. The groove's bottom sits 3 sqrt(3)/16 P past the
    # pitch line: 0.37360 x 25.4 + 2 x 0.32476 x 0.94074 = 10.1005 mm across
    npt = hole_tables.taper_thread("npt", "1/8")
    check(
        "1/8 NPT: the groove 10.1005 wide at the opening", near(npt.crest, 10.1005, 1e-5), npt.crest
    )
    # ISO 7-1, Rc 1/2: the gauge diameter 20.955
    check("Rc 1/2: 20.955", hole_tables.taper_thread("bspt", "1/2").crest == 20.955)

    for kind, size in (("npt", "1/8"), ("bspt", "1/2")):
        name = "%s %s" % (kind, size)
        doc, made, taper, c = _pipe_hole(kind, size, extent="distance", depth=12.0)
        shape = made.Shape
        check("%s: one valid solid" % name, shape.isValid() and len(shape.Solids) == 1)
        points = _crests(shape, c, c, 30.0, 12.0)
        walls = [abs(r - (taper.minor / 2 - z / 32)) < 1e-3 for z, r in points]
        check("%s: the ridges lie on the drilled cone" % name, sum(walls) >= 8, points)
        # how far past the cone the grooves go, all the way down (1 in 16)
        deepest = max(r + z / 32 for z, r in points)
        limit = taper.crest / 2
        check(
            "%s: the grooves reach the standard's diameter" % name,
            limit - 0.06 < deepest < limit + 0.01,
            (deepest, limit),
        )
        down = [r + z / 32 for z, r in points if z > 8]
        check(
            "%s: and still do near the bottom" % name,
            limit - 0.06 < max(down) < limit + 0.01,
            max(down),
        )
        check("%s: read back Modeled" % name, hole.read(made)["modeled"] is True)
        check("%s: no drawn thread besides" % name, hole.cosmetic_threads(made) == [])
        before = shape.Volume
        path = os.path.join(tempfile.mkdtemp(), "p.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        made = [o for o in doc.Objects if o.TypeId == "PartDesign::Hole"][0]
        made.touch()
        doc.recompute()
        check(
            "%s: the same after opening" % name,
            near(made.Shape.Volume, before),
            (made.Shape.Volume, before),
        )
        if kind == "npt":
            rim = [
                "Edge%d" % i
                for i, e in enumerate(made.Shape.Edges, 1)
                if all(near(p.z, 30.0) for p in e.discretize(5))
                and all((p - V(c, c, 30)).Length < taper.major for p in e.discretize(5))
            ]
            check("the rim of a pipe thread: some edges", bool(rim), len(rim))
            from fission180 import fillet_core as core

            spec = core.default_spec("chamfer")
            spec["sets"][0].update(distance=0.5, count=1)
            try:
                bevelled = fillet_sets.make(hole.owner_body(made), made, spec, rim[:1])
                before = made.Shape.Volume
                doc.recompute()
                # 0.5 x 0.5 / 2 round a circle of about the drill's radius, less the grooves (a straight M10: 0.43 of it)
                most = 0.125 * 2 * math.pi * (taper.minor / 2 + 0.5 / 3) + 0.1
                gone = before - bevelled.Shape.Volume
                ok = bevelled.Shape.isValid() and 0.2 * most < gone < most
                check("the rim of a pipe thread takes a chamfer", ok, (gone, most, bevelled.State))
            except Exception as exc:
                check("the rim of a pipe thread takes a chamfer", False, exc)
        options = hole.read(made)
        options["modeled"] = False
        hole.apply(made, options)
        doc.recompute()
        r0, r1 = taper.minor / 2, taper.minor / 2 - 12 / 32.0
        cone = math.pi * 12 / 3 * (r0 * r0 + r0 * r1 + r1 * r1)
        left = made.BaseFeature.Shape.Volume - made.Shape.Volume if kind == "npt" else None
        if left is not None and made == hole.owner_body(made).Tip:
            check("Modeled off again: the plain cone", near(left, cone, 1e-5), (left, cone))
        else:
            check("Modeled off again", not made.Threaded and near(made.Diameter.Value, taper.minor))
        App.closeDocument(doc.Name)
    _doc, made, taper, c = _pipe_hole("npt", "1/4", extent="all")
    low = [r for z, r in _crests(made.Shape, c, c, 30.0, 30.0) if z > 28]
    check(
        "through: the thread goes on to the far side",
        low and max(low) > taper.crest / 2 - 30 / 32.0 - 0.06,
        low,
    )


# -- Move of faces of several bodies (move_face.build_all) and the AI's op ---------------------------
def case_faces():
    from fission180 import move_face
    from fission180.ai.ops.core import Builder

    doc = App.newDocument("Faces")
    made = []
    for i in range(2):
        body = doc.addObject("PartDesign::Body", "Body%d" % (i + 1))
        box = body.newObject("PartDesign::AdditiveBox", "Block%d" % (i + 1))
        box.Length = box.Width = 20
        box.Height = 10
        body.Placement = App.Placement(V(30 * i, 0, 0), App.Rotation(V(0, 0, 1), 90 * i))
        made.append(box)
    doc.recompute()
    tops = [(box, [_top(box.Shape)]) for box in made]
    side = (
        "Face%d" % [i for i, f in enumerate(made[1].Shape.Faces, 1) if f.normalAt(0, 0).y < -0.9][0]
    )
    options = {
        "faces": tops[0],
        "more_faces": [(made[1], [side])],
        "move_type": "translate",
        "dx": 5.0,
    }
    # the second block is turned 90 degrees: its -Y face looks along the design's +X
    steps = move_face.build_all(options)
    doc.recompute()
    got = [round(s.Shape.Volume, 6) for s in steps]
    check(
        "a top moved sideways stays, a turned block's side goes 5 out", got == [4000.0, 5000.0], got
    )
    read, again = move_face.read_all(steps[1])
    check("read from either step", again == steps and len(move_face.groups(read)) == 2)
    steps = move_face.build_all(move_face.with_groups(read, [(made[1], [side])]), again)
    doc.recompute()
    left = [o for o in doc.Objects if move_face.is_move_face(o)]
    check("a body dropped loses its step", left == steps and len(steps) == 1, left)

    builder = Builder(App.newDocument("FacesAI"))
    for sid, x in (("a", 0), ("b", 30)):
        sketch = {"op": "sketch", "id": "s" + sid, "plane": "XY"}
        builder.run(dict(sketch, geometry=[{"rect": [x, 0, x + 20, 20]}]))
        step = {"op": "extrude", "id": sid, "profile": "s" + sid, "distance": 10}
        builder.run(dict(step, operation="new_body"))
    move = {"op": "move_face", "id": "m", "faces": {"normal": [0, 0, 1]}, "move": [0, 0, 5]}
    builder.run(dict(move, more_faces=[{"body": "a", "faces": {"normal": [0, 0, 1]}}]))
    got = sorted(round(o.Shape.Volume, 6) for o in builder.doc.findObjects("PartDesign::Body"))
    check("the AI's step moves faces of two bodies", got == [6000.0, 6000.0], got)


# -- the features of a design without history (direct_features) ---------------------------------------
def _direct_box():
    """A box 40 x 30 x 20 in a direct design, made in one bake: "Box 1"."""
    from fission180 import direct

    doc = App.newDocument("Direct")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 30, 20
    doc.recompute()
    direct.history_off(doc)
    return doc, body


def _bake(doc):
    from fission180 import direct

    doc.recompute()
    direct.bake(doc)
    doc.recompute()


def _edges_at(shape, *points):
    names = []
    for p in points:
        names += [
            "Edge%d" % i
            for i, e in enumerate(shape.Edges, 1)
            if (e.CenterOfMass - V(*p)).Length < 1e-5
        ]
    return names


def _titles_of(body):
    from fission180 import direct_features

    return [r["title"] for r in direct_features.records(body)]


def case_direct():
    from fission180 import blend, direct, direct_features as df, hole, move

    pi = math.pi
    doc, body = _direct_box()
    check("the box is listed", len(df.records(body)) == 1, _titles_of(body))
    blend.make(body, body.Tip, _edges_at(body.Shape, (20, 0, 20)), "fillet", {"radius": 3.0})
    _bake(doc)
    check(
        "a fillet is baked",
        body.Tip.TypeId == "PartDesign::FeatureBase" and len(direct.rows(body)) >= 1,
    )
    check("and listed as Fillet 1", _titles_of(body)[1:] == ["Fillet 1"], _titles_of(body))
    blend.make(body, body.Tip, _edges_at(body.Shape, (20, 30, 20)), "fillet", {"radius": 2.0})
    _bake(doc)
    check("the second one is Fillet 2", _titles_of(body)[2:] == ["Fillet 2"], _titles_of(body))
    top = _top(body.Tip.Shape)
    hole.make_single(
        body,
        body.Tip,
        top,
        V(20, 15, 20),
        dict(diameter=6.0, extent="distance", depth=8.0, drill_point="flat"),
    )
    _bake(doc)
    check("the hole too", _titles_of(body)[3:] == ["Hole 1"], _titles_of(body))
    corner = 1 - pi / 4
    volume = 24000 - 40 * corner * (9 + 4) - pi * 9 * 8
    check("the part by hand", near(body.Shape.Volume, volume), (body.Shape.Volume, volume))

    # the first fillet: 3 -> 5, with what came after it in place
    first = df.records(body)[1]
    step = df.prepare_edit(body, first["id"])
    check(
        "it comes back as a fillet step of 3 mm",
        step.TypeId == blend.FILLET and near(step.Radius.Value, 3.0),
    )
    check("the part is the same meanwhile", near(body.Shape.Volume, volume), body.Shape.Volume)
    step.Radius = 5
    _bake(doc)
    volume -= 40 * corner * (25 - 9)
    check("edited to 5 mm", near(body.Shape.Volume, volume), (body.Shape.Volume, volume))
    check(
        "the list keeps its place and name",
        _titles_of(body)[1:] == ["Fillet 1", "Fillet 2", "Hole 1"],
        _titles_of(body),
    )
    # the hole: 6 -> 10 wide
    step = df.prepare_edit(body, df.records(body)[3]["id"])
    options = hole.read(step)
    check("the hole comes back", hole.is_hole(step) and near(options["depth"], 8.0), options)
    options["diameter"] = 10.0
    hole.apply(step, options)
    _bake(doc)
    volume -= pi * (25 - 9) * 8
    check("a hole of 10", near(body.Shape.Volume, volume), (body.Shape.Volume, volume))

    # moved: the records go with the body
    move.build(dict(bodies=[body], move_type="free", dx=100.0, rz=90.0))
    _bake(doc)
    check(
        "a Move keeps them",
        _titles_of(body)[1:] == ["Fillet 1", "Fillet 2", "Hole 1"],
        _titles_of(body),
    )
    step = df.prepare_edit(body, df.records(body)[2]["id"])
    step.Radius = 1
    _bake(doc)
    volume += 40 * corner * (4 - 1)
    check(
        "edited after the Move: Fillet 2 from 2 to 1",
        near(body.Shape.Volume, volume),
        (body.Shape.Volume, volume),
    )

    # deleted, dissolved, saved
    df.remove(body, df.records(body)[3]["id"])
    _bake(doc)
    volume += pi * 25 * 8
    check("the hole deleted: closed", near(body.Shape.Volume, volume), (body.Shape.Volume, volume))
    check(
        "and gone from the list", _titles_of(body)[1:] == ["Fillet 1", "Fillet 2"], _titles_of(body)
    )
    df.dissolve(body, df.records(body)[2]["id"])
    check(
        "dissolved: the list only",
        _titles_of(body)[1:] == ["Fillet 1"] and near(body.Shape.Volume, volume),
    )
    try:
        df.prepare_edit(body, df.records(body)[0]["id"])
        check("the box is not edited", False)
    except df.FeatureError as exc:
        check("the box is not edited", "Press Pull" in str(exc), exc)
    path = os.path.join(tempfile.mkdtemp(), "d.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    body = doc.findObjects("PartDesign::Body")[0]
    check("saved and opened", _titles_of(body)[1:] == ["Fillet 1"], _titles_of(body))
    direct.history_on(doc)
    check("history on: a base feature, no list", _titles_of(body) == [], _titles_of(body))


def _edited(what, prepare, change, volume, tol=1e-6):
    """A direct box with prepare(body) baked into it, its last feature edited by change(step)."""
    from fission180 import direct_features as df

    doc, body = _direct_box()
    if what.startswith("placed"):
        body.Placement = App.Placement(V(7, 8, 9), App.Rotation(V(1, 2, 3), 50))
        doc.recompute()
    prepare(body)
    _bake(doc)
    before = body.Shape.Volume
    try:
        step = df.prepare_edit(body, df.records(body)[-1]["id"])
        doc.recompute()
        check(
            "%s: the same part while it is edited" % what,
            near(body.Shape.Volume, before, 1e-5),
            (body.Shape.Volume, before),
        )
        change(step)
        _bake(doc)
        check(
            "%s: edited" % what, near(body.Shape.Volume, volume, tol), (body.Shape.Volume, volume)
        )
        check("%s: one record still" % what, len(df.records(body)) == 2, _titles_of(body))
    except df.FeatureError as exc:
        check(what, False, exc)
    return doc, body


def case_direct_blends():
    from fission180 import blend, direct_features as df, fillet_core, fillet_sets

    corner = 1 - math.pi / 4

    def chamfer(body):
        names = _edges_at(body.Tip.Shape, (20, 0, 20), (40, 15, 20))
        blend.make(body, body.Tip, names, "chamfer", {"distance": 2.0})

    def size(step):
        step.Size = 4

    # two chamfers of 4 along 40 and 30 that meet at a corner: the prisms, less their overlap
    # (a pyramid 4 x 4 x 4: 64 / 3)
    _edited("a chamfer of two edges", chamfer, size, 24000 - 8 * 70 + 64 / 3.0)

    def every(body):
        names = ["Edge%d" % i for i in range(1, 13)]
        blend.make(body, body.Tip, names, "fillet", {"radius": 2.0})

    def radius(value):
        def change(step):
            step.Radius = value

        return change

    def rounded(r):  # a box with every edge and corner rounded (Steiner)
        a, b, c = 40 - 2 * r, 30 - 2 * r, 20 - 2 * r
        flat = a * b * c + 2 * r * (a * b + b * c + a * c)
        return flat + math.pi * r * r * (a + b + c) + 4 / 3.0 * math.pi * r**3

    _edited("every edge of the box", every, radius(3.0), rounded(3.0))
    _edited("placed: every edge", every, radius(1.0), rounded(1.0))

    def sets(body):
        spec = fillet_core.default_spec("fillet")
        spec["sets"] = [fillet_core.new_set("fillet"), fillet_core.new_set("fillet")]
        spec["sets"][0].update(radius=3.0, count=1)
        spec["sets"][1].update(radius=2.0, count=1)
        shape = body.Tip.Shape
        refs = _edges_at(shape, (20, 0, 20)) + _edges_at(shape, (20, 30, 20))
        fillet_sets.make(body, body.Tip, spec, refs)

    def second(step):
        step.Size2 = 6.0

    _edited("two sets", sets, second, 24000 - 40 * corner * (9 + 36))

    # a hole drilled down through the round: the edge comes back with the hole in it, or the
    # reason is said; the body is never left changed
    doc, body = _direct_box()
    blend.make(body, body.Tip, _edges_at(body.Tip.Shape, (20, 0, 20)), "fillet", {"radius": 5.0})
    _bake(doc)
    cut = body.newObject("PartDesign::SubtractiveCylinder", "Bore")
    cut.Radius, cut.Height = 1, 20
    cut.AttachmentOffset = App.Placement(V(20, 2, 0), App.Rotation())
    cut.Placement = App.Placement(V(20, 2, 0), App.Rotation())
    _bake(doc)
    before = body.Shape.Volume
    check("a bore through the round is listed too", len(df.records(body)) == 3, _titles_of(body))
    doc.openTransaction("try")
    try:
        step = df.prepare_edit(body, df.records(body)[1]["id"])
        step.Radius = 3
        _bake(doc)
        doc.commitTransaction()
        want = 24000 - 40 * corner * 9
        got = body.Shape.Volume
        check(
            "the round under the bore edited",
            want - math.pi * 20 < got < want - math.pi * 15,
            (got, want),
        )
    except df.FeatureError as exc:
        doc.abortTransaction()
        doc.recompute()
        check("refused with the reason", "later change" in str(exc), exc)
        check("the body as it was", near(body.Shape.Volume, before), body.Shape.Volume)


# -- Delete Face on one wall of a pocket (delete_heal.carried_on) ------------------------------------
def case_wall():
    from fission180 import delete

    box = Part.makeBox(60, 40, 20)
    tool = Part.makeBox(20, 16, 8, V(20, 12, 12))  # a pocket 20 x 16, 8 deep, 20 from the end

    def gone(what, shape, at, volume):
        face = [f for f in shape.Faces if (f.CenterOfMass - V(*at)).Length < 1e-6][0]
        try:
            got = delete.heal(shape, [face])
            ok = got.isValid() and len(got.Solids) == 1 and near(got.Volume, volume)
            check(what, ok, (got.Volume, volume))
        except delete.DeleteError as exc:
            check(what, False, exc)

    pocket = box.cut(tool)
    wall = (20, 20, 16)
    way_out = 20 * 16 * 8  # from the wall to the part's end
    gone("a pocket's wall: it opens out at the side", pocket, wall, pocket.Volume - way_out)
    beside = box.cut([tool, Part.makeBox(8, 16, 8, V(5, 12, 12))])
    gone("with a second pocket on the way", beside, wall, pocket.Volume - way_out)
    step = box.cut(Part.makeBox(10, 40, 14, V(0, 0, 6))).cut(tool)
    gone("out to a step", step, wall, step.Volume - 10 * 16 * 8)
    through = box.cut(Part.makeBox(20, 16, 20, V(20, 12, 0)))
    gone("a through pocket's wall", through, (20, 20, 10), through.Volume - 20 * 16 * 20)
    slot = box.cut(Part.makeBox(60, 16, 8, V(0, 12, 12)))
    gone("an open slot's wall: no walls beside it, the slot closes", slot, (30, 12, 16), box.Volume)
    near_end = box.cut(Part.makeBox(20, 16, 8, V(35, 12, 12)))  # off the middle of the top face
    gone("a pocket near the end: the same", near_end, (35, 20, 16), near_end.Volume - 35 * 16 * 8)
    gone("its short way out", near_end, (55, 20, 16), near_end.Volume - 5 * 16 * 8)
    gone("a pocket's floor: open below", pocket, (30, 20, 12), pocket.Volume - 20 * 16 * 12)
    # a plate's top with something standing on it is no pocket's floor: refused, nothing cut
    round_boss = box.fuse(Part.makeCylinder(5, 5, V(30, 20, 20))).removeSplitter()
    square_boss = box.fuse(Part.makeBox(10, 10, 5, V(25, 15, 20))).removeSplitter()
    for what, plate in (("round", round_boss), ("square", square_boss)):
        top = [f for f in plate.Faces if abs(f.CenterOfMass.z - 20) < 1e-6 and f.Area > 2000]
        try:
            delete.heal(plate, top)
            check("a plate's top under a %s boss is refused" % what, False)
        except delete.DeleteError:
            check("a plate's top under a %s boss is refused" % what, len(top) == 1)
    cup = box.cut(Part.makeCylinder(8, 8, V(30, 20, 12)))
    gone("a round pocket's floor: open below", cup, (30, 20, 12), 48000 - math.pi * 64 * 20)
    hole = box.cut(Part.makeCylinder(5, 20, V(30, 20, 0)))
    gone("a hole's wall still closes the hole", hole, (30, 20, 10), box.Volume)


CASES = [
    case_wall,
    case_direct,
    case_direct_blends,
    case_faces,
    case_pipe,
    case_variable,
    case_snap,
    case_placing,
    case_round,
    case_round_holes,
    case_round_refused,
    case_round_old,
]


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
