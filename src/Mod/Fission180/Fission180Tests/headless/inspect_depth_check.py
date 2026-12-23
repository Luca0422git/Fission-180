# SPDX-License-Identifier: LGPL-2.1-or-later
"""The INSPECT panel against numbers worked out another way (2026-12-22): Measure, Section
Analysis, the surface analyses, Properties, Center of Mass and Interference on bodies that stand
in a moved component inside another moved component. The other way is a plain Part shape put
where the body must be, a formula from a textbook, or points taken from the exact surface.

In real FreeCAD without a window (run by unit/test_inspect_depth_freecad.py). One line each:
"inspect depth OK <name>" or "inspect depth BAD <name>: <found>", at the end "inspect depth done
<count>". CASES="name name" runs only those."""

import math
import os

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock

V = App.Vector
PI = math.pi
_checks = {"n": 0}
OUTER = App.Placement(V(100, 20, -30), App.Rotation(V(0, 0, 1), 30))
INNER = App.Placement(V(5, -7, 11), App.Rotation(V(1, 0, 0), 90))
PLACE = App.Placement(V(2, 3, 4), App.Rotation(V(0, 1, 0), 45))
WORLD = OUTER.multiply(INNER).multiply(PLACE)


def check(name, ok, *found):
    _checks["n"] += 1
    if ok:
        print("inspect depth OK %s" % name, flush=True)
    else:
        print("inspect depth BAD %s: %s" % (name, str(found)[:900]), flush=True)


def near(a, b, tol=1e-6):
    return a is not None and abs(a - b) <= tol * max(1.0, abs(b))


class Design:
    """A design with a component Inner in a component Outer, both moved and turned."""

    def __init__(self):
        self.doc = App.newDocument("Depth")
        self.outer = self.doc.addObject("App::Part", "Outer")
        self.inner = self.doc.addObject("App::Part", "Inner")
        self.outer.addObject(self.inner)
        self.outer.Placement, self.inner.Placement = OUTER, INNER
        self.doc.recompute()

    def body(self, name, shape, inside=True):
        body = self.doc.addObject("PartDesign::Body", name)
        raw = self.doc.addObject("Part::Feature", name + "Raw")
        raw.Shape = shape
        body.BaseFeature = raw
        if inside:
            self.inner.addObject(body)
            body.Placement = PLACE
        self.doc.recompute()
        return body

    def mesh(self, name, mesh, inside=True):
        obj = self.doc.addObject("Mesh::Feature", name)
        obj.Mesh = mesh
        if inside:
            self.inner.addObject(obj)
            obj.Placement = PLACE
        self.doc.recompute()
        return obj

    def close(self):
        App.closeDocument(self.doc.Name)


def there(shape, place=WORLD):
    out = shape.copy()
    out.transformShape(place.toMatrix())
    return out


def block():
    return Part.makeBox(10, 20, 30).fuse(Part.makeCylinder(3, 35, V(5, 10, 0))).removeSplitter()


def mesh_of(shape):
    import MeshPart

    return MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.001, AngularDeflection=0.05)


# -- Measure -------------------------------------------------------------------------------------
def measure_moved():
    """Whole bodies, components, faces and origins are measured where they stand."""
    from fission180 import measure as m

    d = Design()
    a, b = d.body("A", block(), inside=False), d.body("B", block())
    want = block().distToShape(there(block()))[0]
    ea = m.entity(a, "", whole_body=True)
    eb = m.entity(b, "", whole_body=True)
    check("two bodies, one in moved components", near(m.relation(ea, eb)["distance"], want))
    check("the other way round", near(m.relation(eb, ea)["distance"], want))
    check("body to component", near(m.relation(ea, m.component_entity(d.outer))["distance"], want))
    faces = there(block()).Faces
    for i in range(len(b.Shape.Faces)):
        f = m.entity(b, "Face%d" % (i + 1)).shape
        gap = min((f.CenterOfMass - g.CenterOfMass).Length + abs(f.Area - g.Area) for g in faces)
        check("face %d where it stands" % (i + 1), gap < 1e-6, gap)
    base = OUTER.multiply(INNER)
    plane = [o for o in d.inner.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
    e = m.entity(plane)
    turned = base.Rotation.multVec(V(0, 0, 1))
    check(
        "a component's origin plane",
        (e.point - base.Base).Length < 1e-9 and abs(abs(e.direction.dot(turned)) - 1) < 1e-9,
    )
    d.close()


def _entity(shape):
    from fission180 import measure as m

    return m.Entity("edge" if shape.ShapeType == "Edge" else "face", None, "", shape=shape)


def measure_shortest():
    """Two poses where OpenCASCADE's first answer is a longer way than the shortest one (found
    among 3,202 random pairs; the bounds are distances of two points taken on the shapes)."""
    from fission180 import measure as m

    ring = Part.Face([Part.Wire(Part.makeCircle(12)), Part.Wire(Part.makeCircle(6))])
    side = [f for f in Part.makeCylinder(5, 20).Faces if type(f.Surface).__name__ == "Cylinder"][0]
    curve = Part.BSplineCurve()
    curve.interpolate([V(0, 0, 0), V(8, 6, 0), V(16, -3, 4), V(25, 2, 8)])
    poses = (
        (
            "cylinder and ring",
            side,
            (-0.022637494, 0.112553987, -0.005643239, 0.993371682),
            (-0.682774904, 4.416140155, -15.619518243),
            (-0.101391702, 0.02868602, -0.085626608, 0.990739582),
            13.409874124958899,
        ),
        (
            "spline and ring",
            curve.toShape(),
            (0.48727862, -0.68581801, 0.40721153, 0.355516488),
            (-2.941595915, 1.984519757, 4.388255146),
            (0.136505934, 0.591905766, -0.191979633, 0.770816136),
            0.11559377344207149,
        ),
    )
    for name, first, turn, base, ring_turn, most in poses:
        a = _entity(there(first, App.Placement(V(), App.Rotation(*turn))))
        b = _entity(there(ring, App.Placement(V(*base), App.Rotation(*ring_turn))))
        for way, r in (("", m.relation(a, b)), (" reversed", m.relation(b, a))):
            check("shortest: %s%s" % (name, way), r["distance"] <= most + 1e-6, r["distance"], most)
            p, q = r["points"]
            check(
                "its two points give it: %s%s" % (name, way),
                near((p - q).Length, r["distance"], 1e-6),
                p,
                q,
            )


def measure_mesh_bodies():
    from fission180 import measure as m

    d = Design()
    a = d.body("A", block(), inside=False)
    cube = Part.makeBox(10, 10, 10)
    me = d.mesh("M", mesh_of(cube))
    e = m.entity(me, "", whole_body=True)
    rows = {name: value for name, value, _q in m.properties(e)}
    check("mesh cube 1000 mm3, 600 mm2", near(rows.get("Volume"), 1000, 1e-9), rows)
    check("mesh cube area", near(rows.get("Area"), 600, 1e-9), rows)
    whole = m.entity(a, "", whole_body=True)
    want = block().distToShape(there(cube))[0]
    check("body to mesh", near(m.relation(whole, e)["distance"], want), want)
    check("mesh to body", near(m.relation(e, whole)["distance"], want), want)
    corner = WORLD.multVec(V(10, 10, 10))
    p = m.entity(me, "", WORLD.multVec(V(9.6, 9.7, 9.8)))
    check("a click takes the nearest corner", (p.point - corner).Length < 1e-5, p.point, corner)
    plane = [o for o in a.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
    low = min(v.Point.z for v in there(cube).Vertexes)
    high = max(v.Point.z for v in there(cube).Vertexes)
    gap = 0.0 if low <= 0 <= high else min(abs(low), abs(high))
    check("mesh to an endless plane", near(m.relation(e, m.entity(plane))["distance"], gap), gap)
    d.close()


def measure_big_meshes():
    """Balls of r 20 with 204,160 triangles: to a block, a line, a point and each other in
    moments (it took a minute); a thing inside a closed mesh is 0 away, as inside a body."""

    import Mesh

    from fission180 import measure as m

    d = Design()
    ball = m.entity(d.mesh("Big", Mesh.createSphere(20, 320), inside=False), "", whole_body=True)
    other = d.mesh("Other", Mesh.createSphere(20, 320), inside=False)
    other.Placement.Base = V(70, 0, 0)
    d.doc.recompute()
    began = work_clock.start()

    def block(size, at):
        shape = Part.makeBox(size, size, size, V(*at))
        return m.Entity("body", None, "", shape=shape)

    line = _entity(Part.makeLine(V(30, -50, 0), V(30, 50, 0)))
    for name, thing, want in (
        ("a block", block(5, (40, -2, -2)), 20),
        ("a line", line, 10),
        ("a point", m.Entity("point", None, "", point=V(0, 0, 50)), 30),
        ("another mesh", m.entity(other, "", whole_body=True), 30),
        ("a block inside", block(2, (3, 3, 3)), 0),
        ("a point inside", m.Entity("point", None, "", point=V(0, 0, 5)), 0),
    ):
        found = m.relation(ball, thing)
        check("big mesh to %s" % name, near(found["distance"], want, 1e-4), found["distance"], want)
        p, q = found["points"]
        check("its points: %s" % name, near((p - q).Length, found["distance"], 1e-6), p, q)
    took = work_clock.since(began)
    check("all six in under a minute", took < 60, took)
    d.close()


def measure_centres():
    """Two holes, r 3 and r 5, 40 x 30 apart: 50 between the centres, 42 between the rims."""
    from fission180 import measure as m

    d = Design()
    plate = Part.makeBox(80, 60, 10)
    plate = plate.cut(Part.makeCylinder(3, 10, V(15, 15, 0)))
    plate = plate.cut(Part.makeCylinder(5, 10, V(55, 45, 0)))
    b = d.body("Plate", plate)

    def rim(radius, top):
        for i, e in enumerate(b.Shape.Edges):
            if type(e.Curve).__name__ == "Circle" and near(e.Curve.Radius, radius):
                z = PLACE.inverse().multVec(e.Curve.Center).z
                if near(z, 10.0 if top else 0.0):
                    return m.entity(b, "Edge%d" % (i + 1))
        return None

    def wall(radius):
        for i, f in enumerate(b.Shape.Faces):
            if type(f.Surface).__name__ == "Cylinder" and near(f.Surface.Radius, radius):
                return m.entity(b, "Face%d" % (i + 1))
        return None

    def rows(x, y):
        return {name: value for name, value, _q in m.results(x, y)[0]}

    r = rows(rim(3, True), rim(5, True))
    check("rims 42 apart", near(r["Distance"], 42), r)
    check("centres 50 apart", near(r.get("Center to Center"), 50), r)
    r = rows(rim(3, True), rim(5, False))
    check("top to bottom rim", near(r.get("Center to Center"), math.sqrt(2600)), r)
    r = rows(wall(3), wall(5))
    check("two holes' walls: axes 50 apart", near(r.get("Axis to Axis"), 50), r)
    check("no centre row for walls", "Center to Center" not in r, r)
    r = rows(wall(3), rim(5, True))
    check("a wall and a rim: axes", near(r.get("Axis to Axis"), 50), r)
    corner = m.Entity("point", None, "", point=WORLD.multVec(V(15, 15, 22)))
    r = rows(corner, rim(3, True))
    check("a point to a centre: 12", near(r.get("Center to Center"), 12), r)
    flat = [
        m.entity(b, "Face%d" % (i + 1))
        for i, f in enumerate(b.Shape.Faces)
        if near(f.Area, 600)
    ][0]
    r = rows(flat, rim(3, True))
    check("a flat face has no centre row", not any("to" in k for k in r), r)
    across = _entity(Part.makeCircle(4, V(0, 0, 0), WORLD.Rotation.multVec(V(1, 0, 0))))
    r = rows(wall(3), across)
    check("axes that are not parallel: no row", "Axis to Axis" not in r, r)
    d.close()


def measure_text():
    from fission180 import measure as m

    check("inches", m.fmt(25.4, "length", 3, "in") == "1.000 in", m.fmt(25.4, "length", 3, "in"))
    check("square inches", m.fmt(645.16, "area", 2, "in") == "1.00 in^2")
    check("litres in cm3", m.fmt(1e6, "volume", 0, "cm") == "1000 cm^3")
    check("no minus nought", m.fmt(-1e-9, "length", 3, "mm") == "0.000 mm")


# -- Section Analysis -------------------------------------------------------------------------------
def section_numbers():
    """A ball of r 10 in moved components, cut offset and tilted: a disc of the right size, the
    right cap left, hatch all over it; the component moved: the cut moves along."""
    from fission180 import section, section_ui

    d = Design()
    ball = d.body("Ball", Part.makeSphere(10))
    plane = [o for o in d.inner.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
    turn = OUTER.multiply(INNER).Rotation
    for dist, x, y, flip in ((8, 0, 0, False), (0, 20, 10, True), (3, -35, 40, False)):
        name = "cut %s/%s/%s%s" % (dist, x, y, " flipped" if flip else "")
        options = {"distance": dist, "x_angle": x, "y_angle": y, "flip": flip}
        cut = section.make(d.doc, (plane, ""), options)
        d.doc.recompute()
        place = cut.CutPlacement
        normal = section.normal_of(place)
        tilt = App.Rotation(V(0, 1, 0), y).multVec(V(0, 0, -1 if flip else 1))
        want = turn.multVec(App.Rotation(V(1, 0, 0), x).multVec(tilt))
        check("%s: direction" % name, (normal - want).Length < 1e-9, normal, want)
        off = (WORLD.Base - place.Base).dot(normal)
        shape = section_ui._placed(ball)
        faces = section.cap_faces(shape, place)
        area = PI * (100 - off * off)
        check("%s: disc" % name, near(sum(f.Area for f in faces), area), area)
        high = 10 - off
        kept = PI * high * high * (30 - high) / 3
        check("%s: what stays" % name, near(section.kept_volume(shape, place), kept, 1e-3), kept)
        lines = section.hatch_lines(faces, place, 0.5)
        covered = 0.5 * sum((q - p).Length for p, q in lines)
        check("%s: hatched all over" % name, near(covered, area, 0.02), covered, area)
        d.outer.Placement = App.Placement(V(-50, 0, 9), App.Rotation(V(1, 1, 0), 77))
        d.doc.recompute()
        section.follow(d.doc)
        middle = d.outer.Placement.multiply(INNER).multiply(PLACE).Base
        now = (middle - cut.CutPlacement.Base).dot(section.normal_of(cut.CutPlacement))
        check("%s: goes along with the component" % name, near(now, off, 1e-9), now, off)
        check("%s: nothing left to compute" % name, "Touched" not in cut.State, cut.State)
        d.outer.Placement = OUTER
        d.doc.recompute()
        section.follow(d.doc)
    d.close()


def section_mesh_bodies():
    """A hollow box with a rod through it, as a mesh and as a solid: the same cut faces."""
    import Mesh

    from fission180 import section, section_mesh

    d = Design()
    solid = Part.makeBox(30, 20, 40).cut(Part.makeBox(10, 8, 20, V(5, 5, 10)))
    solid = solid.fuse(Part.makeCylinder(4, 60, V(24, 10, 0)))
    obj = d.mesh("M", mesh_of(solid))
    check("a section takes the mesh body", obj in section.cut_objects(d.doc))
    body, exact = section_mesh.of(obj), there(solid)
    for name, base, turn in (
        ("through the hollow", V(15, 10, 20), App.Rotation()),
        ("along its top", V(15, 10, 40), App.Rotation()),
        ("tilted", V(15, 10, 20), App.Rotation(V(1, 2, 3), 50)),
        ("along the hollow's wall", V(5, 10, 20), App.Rotation(V(0, 1, 0), 90)),
        ("past it", V(15, 10, 900), App.Rotation()),
    ):
        place = WORLD.multiply(App.Placement(base, turn))
        faces = section.cap_faces(body, place)
        area = sum(f.Area for f in faces)
        want = sum(f.Area for f in section.cap_faces(exact, place))
        check("mesh cut %s" % name, abs(area - want) <= 2e-3 * max(1, want), area, want)
        covered = 0.5 * sum((q - p).Length for p, q in section.hatch_lines(faces, place, 0.5))
        check("mesh hatch %s" % name, abs(covered - area) <= 0.02 * max(1, area), covered, area)
    ball = Mesh.createSphere(20, 40)
    ball.removeFacets([0, 1, 2])
    torn = section_mesh.of(d.mesh("Torn", ball, inside=False))
    check("an open mesh has no cut face", section.cap_faces(torn, App.Placement()) == [])
    check("but is cut", not torn.isNull())
    d.close()


# -- the surface analyses ------------------------------------------------------------------------
def _analysis(d, kind, entries, **values):
    from fission180 import surface_analysis as sa

    obj = sa.make(d.doc, kind)
    sa.set_targets(obj, entries)
    for name, value in values.items():
        setattr(obj, name, value)
    d.doc.recompute()
    return obj


def curvature_numbers():
    """Torus 20 / 5: -1/5 round the tube and -cos t / (20 + 5 cos t) round the ring, everywhere;
    a hole of r 4 is concave, an inner round of r 2.5 has radius 2.5, a sharp one is found."""
    from fission180 import analysis_core as core
    from fission180 import surface_analysis as sa

    d = Design()
    m = sa.mesh(d.body("Ring", Part.makeTorus(20, 5)), (), False, True)
    back = PLACE.inverse()
    wrong = []
    for p, k in zip(m.points, m.curvatures):
        q = back.multVec(V(*p))
        r = math.hypot(q.x, q.y)
        t = (r - 20) / math.hypot(r - 20, q.z)
        want = sorted((-0.2, -t / (20 + 5 * t)))
        if max(abs(a - b) for a, b in zip(sorted(k), want)) > 2e-3:
            wrong.append((k, want))
    check("torus: %d points" % len(m.points), len(m.points) > 1000 and not wrong, wrong[:2])
    plate = Part.makeBox(30, 30, 10).cut(Part.makeCylinder(4, 10, V(15, 15, 0)))
    m = sa.mesh(d.body("Hole", plate), (), False, True)
    kinds = {tuple(round(x, 6) for x in sorted(k)) for k in m.curvatures}
    check("a hole of r 4 is concave, 1/4", kinds == {(0.0, 0.0), (0.0, 0.25)}, kinds)
    ell = Part.makeBox(30, 30, 10).fuse(Part.makeBox(10, 30, 30)).removeSplitter()
    inner = [e for e in ell.Edges if near(e.Length, 30) and near(e.CenterOfMass.x, 10)]
    inner = [e for e in inner if near(e.CenterOfMass.z, 10)]
    sharp = sa.sharp_concave_edges(d.body("L", ell))
    check("one sharp inner edge", len(sharp) == 1, sharp)
    m = sa.mesh(d.body("Round", ell.makeFillet(2.5, inner)), (), False, True)
    radii = {core.concave_radius(*k) for k in m.curvatures}
    radii = {None if r is None else round(r, 6) for r in radii}
    check("the inner round's radius", radii == {None, 2.5}, radii)
    d.close()


def comb_numbers():
    """Ellipse 20 x 10: curvature a/b2 = 0.2 at the ends, b/a2 = 0.025 at the sides: 8 to 1.
    Rounds of r 5 and r 50 on two bodies: 10 to 1."""
    from fission180 import surface_analysis as sa

    d = Design()
    outline = Part.Wire(Part.Ellipse(V(), 20, 10).toShape())
    b = d.body("Oval", Part.Face(outline).extrude(V(0, 0, 5)))

    def rounds(body):
        return ["Edge%d" % (i + 1) for i, e in enumerate(body.Shape.Edges) if e.isClosed()][:1]

    def tall(data):
        return [
            [(V(*tip) - V(*foot)).Length for foot, tip, _c in curves[0]["teeth"]]
            for _o, curves in data
        ]

    obj = _analysis(d, sa.COMB, [(b, rounds(b))], Density=9)
    teeth = tall(sa.comb_data(obj))[0]
    check("ellipse 8 to 1", near(max(teeth) / min(teeth), 8), teeth)
    foot, tip, _c = sa.comb_data(obj)[0][1][0]["teeth"][0]
    foot, tip = (PLACE.inverse().multVec(V(*p)) for p in (foot, tip))
    out = near(abs(foot.x), 20) and abs(tip.x) > 20 and abs(tip.y) < 1e-6
    check("teeth point outward", out, foot, tip)
    small = d.body("Small", Part.makeCylinder(5, 10), inside=False)
    large = d.body("Large", Part.makeCylinder(50, 10), inside=False)
    obj = _analysis(d, sa.COMB, [(small, rounds(small)), (large, rounds(large))])
    a, b = tall(sa.comb_data(obj))
    check("r 5 and r 50 on two bodies: 10 to 1", near(max(a) / max(b), 10), max(a), max(b))
    tops = [
        (o, ["Face%d" % (i + 1) for i, f in enumerate(o.Shape.Faces) if len(f.Edges) == 3])
        for o in (small, large)
    ]
    obj = _analysis(d, sa.ISOCURVE, tops, IsoType="V", ShowCombs=True)
    a, b = tall(sa.iso_data(obj))
    check("the same on their isocurves", near(max(a) / max(b), 10), max(a), max(b))
    d.close()


def draft_and_access():
    """A cone 20 to 10 over 40: a draft of atan(10 / 40); a table: only its top is reached. The
    component turned: the pull direction picked on it turns along."""
    from fission180 import analysis_core as core
    from fission180 import surface_analysis as sa
    from fission180 import surface_analysis_ui as ui

    d = Design()
    b = d.body("Cone", Part.makeCone(20, 10, 40))
    top = [i for i, f in enumerate(b.Shape.Faces) if near(f.Area, PI * 100)][0]
    obj = _analysis(d, sa.DRAFT, [(b, [])], PullDirection=(b, ["Face%d" % (top + 1)]))
    want = WORLD.Rotation.multVec(V(0, 0, 1))
    check("pull direction", (obj.PullVector - want).Length < 1e-9, obj.PullVector, want)

    def angles():
        pull = ui._rel(sa.parent_placement(b).Rotation, ui._vec(obj.PullVector))
        return sorted({round(core.draft_angle(n, pull), 4) for n in sa.mesh(b).normals})

    hand = [-90.0, round(math.degrees(math.atan(0.25)), 4), 90.0]
    check("draft of a cone", angles() == hand, angles())
    d.outer.Placement = App.Placement(V(-50, 0, 9), App.Rotation(V(1, 1, 0), 77))
    d.doc.recompute()
    sa.follow(d.doc)
    want = d.outer.Placement.multiply(INNER).multiply(PLACE).Rotation.multVec(V(0, 0, 1))
    check("the pull turns along", (obj.PullVector - want).Length < 1e-9, obj.PullVector, want)
    check("the same draft", angles() == hand, angles())
    table = Part.makeBox(30, 30, 5, V(0, 0, 20)).fuse(Part.makeBox(10, 10, 20, V(10, 10, 0)))
    table = table.fuse(Part.makeBox(30, 30, 5, V(0, 0, -5))).removeSplitter()
    t = d.body("Table", table)
    faces = [i for i, f in enumerate(t.Shape.Faces) if near(f.Area, 900)]
    back = PLACE.inverse()
    top = max(faces, key=lambda i: back.multVec(t.Shape.Faces[i].CenterOfMass).z)
    obj = _analysis(d, sa.ACCESSIBILITY, [(t, [])], PullDirection=(t, ["Face%d" % (top + 1)]))
    m = sa.mesh(t)
    pull = ui._rel(sa.parent_placement(t).Rotation, ui._vec(obj.PullVector))
    wrong = 0
    for p, n, c in zip(m.points, m.normals, sa.access_colors(obj, m, t, pull)):
        up = back.Rotation.multVec(V(*n)).z > 0.5 and near(back.multVec(V(*p)).z, 25)
        wrong += up != (c == core.ACCESSIBLE)
    check("only the table's top is reached", len(m.points) > 100 and wrong == 0, wrong)
    d.close()


# -- Properties, Center of Mass, Interference ------------------------------------------------------
def _textbook(blocks):
    """(mass, centre, inertia at the centre, at the origin) of blocks [(l, w, h, placement,
    density)], from m (w2 + h2) / 12 and the parallel axis rule."""
    import numpy as np

    mass, first, about = 0.0, np.zeros(3), np.zeros((3, 3))
    for l, w, h, place, rho in blocks:
        t = place.toMatrix()
        turn = np.array([[t.A11, t.A12, t.A13], [t.A21, t.A22, t.A23], [t.A31, t.A32, t.A33]])
        m = l * w * h * rho
        c = turn @ np.array([l / 2, w / 2, h / 2]) + np.array([t.A14, t.A24, t.A34])
        own = np.diag([w * w + h * h, l * l + h * h, l * l + w * w]) * m / 12
        about += turn @ own @ turn.T + m * (c @ c * np.eye(3) - np.outer(c, c))
        mass += m
        first += m * c
    c = first / mass
    return mass, c, about - mass * (c @ c * np.eye(3) - np.outer(c, c)), about


def mass_numbers():
    import numpy as np

    from fission180 import analysis, material, properties_ui

    d = Design()
    a = d.body("A", Part.makeBox(10, 20, 30), inside=False)
    b = d.body("B", Part.makeBox(8, 12, 40))
    rho = material.effective(a)[1]
    first, second = (10, 20, 30, App.Placement(), rho), (8, 12, 40, WORLD, rho)
    for name, blocks, picked in (
        ("moved body", [second], [b]),
        ("both bodies", [first, second], [a, b]),
    ):
        mass, centre, own, origin = _textbook(blocks)
        found = properties_ui.gather(d.doc, picked)[0]
        check("%s: mass" % name, near(found["mass"], mass, 1e-9), found["mass"], mass)
        for key, want in (("center", centre), ("inertia_center", own), ("inertia_origin", origin)):
            off = np.abs(np.array(found[key]) - want).max()
            check("%s: %s" % (name, key), off <= 1e-6 * np.abs(want).max(), found[key], want)
    com = analysis.make_com(d.doc, [a, b])
    d.doc.recompute()
    want = V(*_textbook([first, second])[1])
    check("Center of Mass", (com.Position - want).Length < 1e-6, com.Position, want)
    d.outer.Placement = App.Placement(V(0, 0, 50), App.Rotation())
    d.doc.recompute()
    place = d.outer.Placement.multiply(INNER).multiply(PLACE)
    want = V(*_textbook([first, (8, 12, 40, place, rho)])[1])
    check("it follows the component", (com.Position - want).Length < 1e-6, com.Position, want)
    d.close()


def mesh_mass_numbers():
    """A block 8 x 12 x 40 with a hollow 2 x 3 x 10, as a mesh in moved components: mass,
    centre and moments as the textbook gives them for the block less the hollow."""
    import numpy as np

    from fission180 import material, properties_ui

    d = Design()
    hollow = Part.makeBox(2, 3, 10, V(1, 2, 5))
    me = d.mesh("M", mesh_of(Part.makeBox(8, 12, 40).cut(hollow)))
    rho = material.effective(me)[1]
    inside = WORLD.multiply(App.Placement(V(1, 2, 5), App.Rotation()))
    mass, centre, own, origin = _textbook([(8, 12, 40, WORLD, rho), (2, 3, 10, inside, -rho)])
    found = properties_ui.gather(d.doc, [me])[0]
    check("mesh: mass", near(found["mass"], mass, 1e-9), found["mass"], mass)
    for key, want in (("center", centre), ("inertia_center", own), ("inertia_origin", origin)):
        off = np.abs(np.array(found[key]) - want).max()
        check("mesh: %s" % key, off <= 1e-6 * np.abs(want).max(), found[key], want)
    want = {"Closed": "Yes", "Oriented": "Yes", "Positive Volume": "Yes"}
    check("mesh analysis", dict(properties_ui.mesh_analysis(me)[0][1]) == want)
    kernel = me.Mesh.copy()
    kernel.removeFacets([0])
    torn = d.mesh("Torn", kernel)
    check("an open mesh holds nothing", properties_ui.gather(d.doc, [torn])[3] == [])
    rows = dict(properties_ui.mesh_analysis(torn)[0][1])
    check("it says open", rows["Closed"] == "No" and rows["Positive Volume"] == "No", rows)
    d.close()


def interference_numbers():
    from fission180 import analysis

    d = Design()
    d.outer.Placement = App.Placement(V(200, 0, 0), App.Rotation())
    d.inner.Placement = App.Placement(V(5, 6, 7), App.Rotation())
    c = d.body("C", Part.makeBox(10, 10, 10))
    c.Placement = App.Placement()
    o = d.body("D", Part.makeBox(10, 10, 10), inside=False)
    plain = analysis.make_interference(d.doc, [c, o])
    touch = analysis.make_interference(d.doc, [c, o], True)
    for name, base, overlap, touching in (
        ("5 x 4 x 3 shared", V(200, 0, 0), 60.0, False),
        ("a face touching", V(195, 6, 7), None, True),
        ("the same place", V(205, 6, 7), 1000.0, False),
        ("an edge touching", V(195, -4, 7), None, False),
    ):
        o.Placement = App.Placement(base, App.Rotation())
        d.doc.recompute()
        found, more = analysis.results(plain), analysis.results(touch)
        if overlap is None:
            check("%s: no overlap" % name, found == [], found)
        else:
            check("%s: %g" % (name, overlap), len(found) == 1 and near(found[0][2], overlap), found)
        want = 1 if touching or overlap else 0
        check("%s: with coincident faces" % name, len(more) == want, more)
    d.close()


def saved_and_opened():
    """Every analysis saved and opened again: the same values, picks and results, and still
    following the model afterwards."""
    import tempfile

    from fission180 import analysis, section
    from fission180 import surface_analysis as sa

    d = Design()
    a, b = d.body("A", block(), inside=False), d.body("B", block())
    b.Placement = OUTER.multiply(INNER).inverse()  # (it stands on A, 5 along X)
    b.Placement.Base = b.Placement.multVec(V(5, 0, 0))
    d.doc.recompute()
    com = analysis.make_com(d.doc, [a, b])
    both = analysis.make_interference(d.doc, [a, b], True)
    plane = [o for o in d.inner.Origin.OriginFeatures if o.Role == "XZ_Plane"][0]
    cut = section.make(d.doc, (plane, ""), {"distance": 4, "x_angle": 15, "flip": True})
    values = {
        sa.ZEBRA: {"Repeats": 12, "Direction": "Horizontal"},
        sa.DRAFT: {"DraftStart": 2, "DraftStop": 7, "PullDirection": (b, ["Face1"])},
        sa.COMB: {"Density": 44, "CombScale": 2.5},
        sa.CURVATURE_MAP: {"MapType": "Principal Maximum", "LimitRadius": 6},
        sa.ISOCURVE: {"IsoCount": 3, "IsoType": "V"},
        sa.ACCESSIBILITY: {"AccessMode": "Both Directions"},
        sa.MIN_RADIUS: {"MinimumRadius": 2, "ToolRadius": 9, "IncludeSharpCurves": True},
    }
    picks = {sa.COMB: ["Edge1", "Edge3"], sa.ISOCURVE: ["Face2"]}
    for kind, options in values.items():
        _analysis(d, kind, [(b, picks.get(kind, []))], **options)
    d.doc.recompute()

    def state(doc):
        found = {}
        for obj in sa.analyses(doc):
            read = sa.read(obj)
            pull = tuple(round(c, 9) for c in obj.PullVector) if "PullVector" in read else None
            read = {k: v for k, v in read.items() if k not in ("PullDirection", "PullVector")}
            entries = [(o.Name, names) for o, names in sa.targets(obj)]
            found[obj.Name] = (str(sorted(read.items(), key=str)), pull, entries, obj.Problem)
        c, i = doc.getObject(com_name), doc.getObject(both_name)
        found["com"] = tuple(round(x, 9) for x in c.Position)
        found["overlap"] = [(x, y, round(v, 6)) for x, y, v in analysis.results(i)]
        found["cut"] = [round(x, 9) for x in doc.getObject(cut_name).CutPlacement.toMatrix().A]
        return found

    com_name, both_name, cut_name = com.Name, both.Name, cut.Name
    before = state(d.doc)
    check("something overlaps", before["overlap"] and before["overlap"][0][2] > 1000, before)
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "Depth.FCStd")
        d.doc.saveAs(path)
        d.close()
        doc = App.openDocument(path)
        after = state(doc)
        for name in before:
            same = before[name] == after.get(name)
            check("opened again: %s" % name, same, before[name], after.get(name))
        doc.recompute()
        check("a recompute changes nothing", state(doc) == before)
        old = V(doc.getObject(com_name).Position)
        doc.getObject("Outer").Placement.Base = OUTER.Base + V(0, 0, 10)
        doc.recompute()
        section.follow(doc)
        rise = doc.getObject(com_name).Position - old
        check("the centre still follows (half of 10)", (rise - V(0, 0, 5)).Length < 1e-6, rise)
        moved = doc.getObject(cut_name).CutPlacement.Base.z - before["cut"][11]
        check("the cut still follows", near(moved, 10), moved)
        App.closeDocument(doc.Name)


def the_ai_measures_bodies():
    """The AI's Measure between whole bodies, and on a face of a named body."""
    from fission180.ai import headless

    host = headless.HeadlessHost()

    def call(tool, **args):
        answer = headless.call(tool, args, host)
        return answer["text"], bool(answer["is_error"])

    call("new_design", name="AiMeasure")
    doc = App.ActiveDocument
    names = []
    for i, x in enumerate((0, 25)):
        body = doc.addObject("PartDesign::Body", "Block%d" % i)
        cube = body.newObject("PartDesign::AdditiveBox", "Cube%d" % i)
        cube.Length, cube.Width, cube.Height = 10, 20, 30
        body.Placement.Base = V(x, 0, 0)
        names.append(body.Name)
    doc.recompute()
    first, second = ({"body": name} for name in names)
    text, error = call("measure", a=first, b=second)
    check("AI: two bodies 15 apart", not error and "distance 15 mm" in text, text)
    text, error = call("measure", a=first)
    check("AI: a body's volume", not error and "6000" in text, text)
    top = {"face": {"type": "plane", "normal": [0, 0, 1]}}
    text, error = call("measure", a=dict(first, **top), b={"plane": "XY"})
    check("AI: a face of the body it names", not error and "distance 30 mm" in text, text)
    text, error = call("measure", a={"body": "Nothing"})
    check("AI: a body that is not there", error, text)
    App.closeDocument(doc.Name)


CASES = (
    saved_and_opened,
    the_ai_measures_bodies,
    measure_moved,
    measure_shortest,
    measure_mesh_bodies,
    measure_big_meshes,
    measure_centres,
    measure_text,
    section_numbers,
    section_mesh_bodies,
    curvature_numbers,
    comb_numbers,
    draft_and_access,
    mass_numbers,
    mesh_mass_numbers,
    interference_numbers,
)


def main():
    wanted = os.environ.get("CASES", "").split()
    for case in CASES:
        if wanted and case.__name__ not in wanted:
            continue
        try:
            case()
        except Exception as exc:
            import traceback

            print(traceback.format_exc()[-1500:], flush=True)
            check("%s raised" % case.__name__, False, exc)
    print("inspect depth done %d" % _checks["n"], flush=True)
