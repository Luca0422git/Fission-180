# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is built on construction planes and axes, and on faces of another part, in real FreeCAD
without a window (Fission180Tests/unit/test_construct_uses_freecad.py runs it): Mirror, Pattern,
Split, Hole, Draft, Replace Face and Revolve about a slanted plane or axis; Extrude to a face or
plane of a part that was moved; New Body of a Revolve or Extrude in a moved part; and all of it
following when the part grows. The part is a block of 40 x 30 x 20 in a component that stands
at the origin, or moved and turned. Numbers worked out by hand.

Prints "construct uses OK|BAD <what>" and "construct uses done <n>"."""

import math
import os
import traceback

import FreeCAD as App
import Part

os.environ.setdefault("FISSION180_AI_NAMES", "off")

V = App.Vector
PI = math.pi
BLOCK = 24000.0
AT_HOME = App.Placement()
MOVED = App.Placement(V(100, 0, 0), App.Rotation(V(1, 2, 3), 50))
ELSEWHERE = App.Placement(V(-7, 8, 9), App.Rotation(V(3, 1, 1), 25))
_state = {"n": 0}


def _print(ok, what):
    _state["n"] += 1
    print("construct uses %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _near(what, got, want, tol=1e-3):
    if isinstance(want, (tuple, list)):
        ok = len(got) == len(want) and all(abs(a - b) <= tol for a, b in zip(got, want))
        _print(ok, "%s: %s (by hand %s)" % (what, [round(a, 4) for a in got], list(want)))
    else:
        _print(abs(got - want) <= tol, "%s: %.4f (by hand %.4f)" % (what, got, want))


# -- the parts -------------------------------------------------------------------------------------
class Scene:
    """Part A (the block) in a component at `place`; part B elsewhere when it is wanted."""

    def __init__(self, place, other=False):
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        self.doc = App.newDocument()
        self.place = place
        self.a, self.solid = self._part("A", Part.makeBox(40, 30, 20), place)
        self.b = self.b_solid = None
        if other:  # its solid fills the same place, turned the other way in its own numbers
            into = ELSEWHERE.inverse().multiply(place).toMatrix()
            twin = Part.makeBox(40, 30, 20).transformed(into, copy=True)
            self.b, self.b_solid = self._part("B", twin, ELSEWHERE)

    def _part(self, name, shape, place):
        body = self.doc.addObject("PartDesign::Body", name)
        solid = body.newObject("PartDesign::Feature", name + "Solid")
        solid.Shape = shape
        body.Tip = solid
        component = self.doc.addObject("App::Part", name + "Component")
        component.addObject(body)
        component.Placement = place
        self.doc.recompute()
        return body, solid

    def face(self, x=None, y=None, z=None, solid=None):
        return self._find("Face", x, y, z, solid)

    def edge(self, x=None, y=None, z=None, solid=None):
        return self._find("Edge", x, y, z, solid)

    def corner(self, x, y, z, solid=None):
        return self._find("Vertex", x, y, z, solid)

    def _find(self, kind, x, y, z, solid):
        """(solid, name) of the face, edge or corner there, as seen from part A."""
        solid = solid or self.solid
        home = solid.getParentGeoFeatureGroup().getGlobalPlacement()
        seen = self.place.inverse().multiply(home)
        items = getattr(solid.Shape, "Vertexes" if kind == "Vertex" else kind + "s")
        for i, item in enumerate(items, 1):
            at = seen.multVec(item.Point if kind == "Vertex" else item.CenterOfMass)
            wanted = zip((x, y, z), (at.x, at.y, at.z))
            if all(w is None or abs(w - v) < 1e-5 for w, v in wanted):
                return solid, "%s%d" % (kind, i)
        raise ValueError("no %s at %s" % (kind, (x, y, z)))

    def construct(self, body, key, refs, **values):
        from fission180 import construct

        made = construct.make(body, key, refs, values or None)
        self.doc.recompute()
        return made

    def grow(self, height):
        self.solid.Shape = Part.makeBox(40, 30, height)
        self.doc.recompute()

    def move_a(self, place):
        self.a.getParentGeoFeatureGroup().Placement = place
        for obj in self.doc.Objects:
            obj.touch()
        self.doc.recompute()

    def seen(self, body):
        """The body's shape in the coordinates of part A as it was placed."""
        from fission180 import bodies

        shape = bodies.global_shape(body).copy()
        shape.transformShape(self.place.inverse().toMatrix())
        return shape

    def heights(self, step):
        from fission180 import bodies

        box = self.seen(bodies.body_of(step)).BoundBox
        return box.ZMin, box.ZMax

    def middle(self, body):
        c = self.seen(body).Solids[0].CenterOfMass
        return c.x, c.y, c.z

    def sketch(self, body, *geometry, place=None, on=None):
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        if on is not None:
            sketch.AttachmentSupport = [on]
            sketch.MapMode = "FlatFace"
        elif place is not None:  # (given as seen from part A)
            here = body.getGlobalPlacement().inverse()
            sketch.Placement = here.multiply(self.place).multiply(place)
        for item in geometry:
            sketch.addGeometry(item, False)
        self.doc.recompute()
        return sketch


def _circle(x, y, r):
    return Part.Circle(V(x, y, 0), V(0, 0, 1), r)


# -- a slanted plane and axis ----------------------------------------------------------------------
def slanted_plane_and_axis():
    """The plane through the block's edge at x 0, z 0 and its edge at x 40, z 20, and the axis
    along the block's side diagonal, made in the block's part and in another one."""
    from fission180 import bodies, drafting, hole, pattern, replace_face, revolve, split

    for place, other in ((MOVED, False), (MOVED, True), (AT_HOME, True)):

        def scene():
            s = Scene(place, other)
            owner, on = (s.b, s.b_solid) if other else (s.a, s.solid)
            low, side, high = [
                s.corner(*at, solid=on) for at in ((0, 0, 0), (0, 30, 0), (40, 0, 20))
            ]
            s.plane = s.construct(owner, "PlaneThreePoints", [low, side, high])
            s.axis = s.construct(owner, "AxisTwoPoints", [low, high])
            s.level = s.construct(owner, "OffsetPlane", [s.face(z=20, solid=on)], distance=-10)
            return s

        where = "%s, %s" % (
            "moved" if place is MOVED else "at home",
            "drawn in another part" if other else "its own",
        )
        s = scene()
        home = bodies.body_of(s.plane)
        _print(home is (s.b if other else s.a), "%s: the plane is in %s" % (where, home.Label))
        s = scene()
        split.build({"body": s.a, "tool": (s.plane, "")})
        s.doc.recompute()
        halves = [b.Shape.Volume for b in bodies.solid_bodies(s.doc) if b is not s.b]
        _near("%s: Split Body by the slanted plane" % where, sorted(halves), (12000, 12000))

        s = scene()
        step = _pattern(pattern, s, "mirror", plane=(s.plane, ""))
        _near(
            "%s: Mirror about it (it goes through the middle)" % where,
            s.middle(pattern.copy_bodies(step)[0]),
            (20, 15, 10),
        )
        s = scene()
        step = _pattern(
            pattern,
            s,
            "rectangular",
            direction=(s.axis, ""),
            quantity=2,
            distance=math.sqrt(2000),
            distribution="spacing",
        )
        got = s.middle(pattern.copy_bodies(step)[0])
        sign = 1 if got[0] > 20 else -1  # (either way along the axis)
        _near(
            "%s: Pattern along the slanted axis" % where,
            got,
            (20 + 40 * sign, 15, 10 + 20 * sign),
        )
        s = scene()
        step = _pattern(pattern, s, "circular", axis=(s.axis, ""), quantity=2)
        _near(
            "%s: half a turn about it" % where,
            s.middle(pattern.copy_bodies(step)[0]),
            (20, -15, 10),
        )

        s = scene()
        hole.make_single(
            s.a,
            s.solid,
            s.face(z=20)[1],
            V(20, 15, 20),
            {"extent": "to", "to": (s.plane, ""), "diameter": 4, "drill_point": "flat"},
        )
        s.doc.recompute()
        _near(
            "%s: Hole down to the plane, 10 deep" % where,
            (BLOCK - s.a.Shape.Volume) / (PI * 4),
            10,
        )
        s = scene()
        drafting.make(s.a, s.solid, (s.level, ""), [s.face(x=40)[1]], {"angle": 5})
        s.doc.recompute()
        side = 10 * math.tan(math.radians(5))  # the wall turns about the height of 10
        ends = [f.Area / 30 for f in s.a.Shape.Faces if abs(f.CenterOfMass.z - 10) > 9.99]
        _near("%s: Draft from the plane at 10" % where, sorted(ends), (40 - side, 40 + side))
        first = s.a.Tip  # 5 more degrees, counted from the wall as it leans now: 10
        wall = [n for n, f in enumerate(first.Shape.Faces, 1) if abs(f.CenterOfMass.x - 40) < 0.5]
        more = {"angle": 5, "angle_mode": "relative"}
        drafting.make(s.a, first, (s.level, ""), ["Face%d" % wall[0]], more)
        s.doc.recompute()
        steep = 10 * math.tan(math.radians(10))
        ends = [f.Area / 30 for f in s.a.Shape.Faces if abs(f.CenterOfMass.z - 10) > 9.99]
        _near("%s: ...5 more, Relative" % where, sorted(ends), (40 - steep, 40 + steep))
        s = scene()
        ground = s.a.getParentGeoFeatureGroup().Origin.OriginFeatures[3]  # its component's XY
        drafting.make(s.a, s.solid, (ground, ""), [s.face(x=40)[1]], {"angle": 5})
        s.doc.recompute()
        ends = [f.Area / 30 for f in s.a.Shape.Faces if abs(f.CenterOfMass.z - 10) > 9.99]
        _near("%s: Draft from its component's ground" % where, sorted(ends), (40 - 2 * side, 40))
        s = scene()
        replace_face.build({"faces": (s.solid, [s.face(z=20)[1]]), "target": (s.plane, "")})
        s.doc.recompute()
        _near("%s: Replace Face, the top by it" % where, s.a.Shape.Volume, 12000)
        s = scene()
        upright = App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), 90))
        ring = s.sketch(s.a, _circle(-20, -20, 3), place=upright)
        step = revolve.make([(ring, "")], (s.axis, ""), {"operation": "new_body"})
        s.doc.recompute()
        radius = abs(-20 * 20 + 20 * 40) / math.sqrt(2000)  # the circle's middle to the axis
        _near(
            "%s: Revolve about the axis (Pappus)" % where,
            bodies.body_of(step).Shape.Volume,
            2 * PI * radius * PI * 9,
            0.02,
        )


def _pattern(pattern, scene, kind, **options):
    options.update(pattern_type="bodies", operation="new_body", objects=[(scene.a, "")])
    step = pattern.build(kind, options)
    scene.doc.recompute()
    return step


# -- another part's face and plane -----------------------------------------------------------------
def extrude_to_another_part():
    """A bar of radius 2 drawn in part B, 50 in front of part A's side, extruded to it (50
    long) and to a plane 5 in front of it (45). Moving part A away later does not bend it."""
    from fission180 import bodies, extrude

    looking = App.Placement(V(90, 15, 10), App.Rotation(V(0, 0, 1), V(-1, 0, 0)))
    for place in (AT_HOME, MOVED):
        name = "moved" if place is MOVED else "at home"
        for what, length in (("face", 50), ("plane", 45)):
            s = Scene(place, True)
            target = s.face(x=40)
            if what == "plane":
                target = (s.construct(s.a, "OffsetPlane", [target], distance=5), "")
            bar = s.sketch(s.b, _circle(0, 0, 2), place=looking)
            step = extrude.make(
                s.b,
                (bar, ""),
                {"operation": "new_body", "extent": "to_object", "extent_object": target},
            )
            s.doc.recompute()
            body = bodies.body_of(step)
            _near("%s: to its %s, volume" % (name, what), body.Shape.Volume, PI * 4 * length)
            _near("...its middle", s.middle(body), (90 - length / 2.0, 15, 10))
            s.move_a(App.Placement(V(0, -300, 0), App.Rotation()))
            _near("...as long after that part went", body.Shape.Volume, PI * 4 * length)


def new_body_in_a_moved_part():
    """A square ring (radius 5 to 10, 4 high) turned about an edge, an axis and the sketch's own
    axis of a moved part, into a New Body: it stands there, and goes along with the part."""
    from fission180 import bodies, revolve

    upright = App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), 90))
    corners = [V(-10, 0, 0), V(-5, 0, 0), V(-5, 4, 0), V(-10, 4, 0)]
    lines = [Part.LineSegment(a, b) for a, b in zip(corners, corners[1:] + corners[:1])]
    for place in (AT_HOME, MOVED):
        name = "moved" if place is MOVED else "at home"
        s = Scene(place)
        square = s.sketch(s.a, *lines, place=upright)
        edge = s.edge(x=0, y=0)
        axis = s.construct(s.a, "AxisEdge", [edge])
        for what, ref in (
            ("an edge", edge),
            ("an axis", (axis, "")),
            ("its V axis", (square, "V_Axis")),
        ):
            step = revolve.make([(square, "")], ref, {"operation": "new_body"})
            s.doc.recompute()
            body = bodies.body_of(step)
            _near("%s: ring about %s, volume" % (name, what), body.Shape.Volume, PI * 300)
            _near("...its middle", s.middle(body), (0, 0, 2))
            away = App.Placement(V(0, -300, 0), App.Rotation())
            s.move_a(away)
            at = bodies.global_shape(body).CenterOfMass
            _near("...moved with its part", (at.x, at.y, at.z), (0, -300, 2))
            s.move_a(place)


# -- the part grows --------------------------------------------------------------------------------
def followed_when_the_part_grows():
    """The block grows from 20 to 26 high: what stands on its top, or on a plane 5 above it, as
    a body of its own goes 6 higher."""
    from fission180 import extrude, primitives, revolve

    for place in (AT_HOME, MOVED):
        name = "moved" if place is MOVED else "at home"

        def check(what, step, before, after):
            _near("%s: %s" % (name, what), s.heights(step), before)
            s.grow(26)
            _near("...6 higher with the part", s.heights(step), after)
            s.grow(20)
            _near("...and back", s.heights(step), before)

        s = Scene(place)
        above = s.construct(s.a, "OffsetPlane", [s.face(z=20)], distance=5)
        box = {"length": 8, "width": 6, "height": 5, "operation": "new_body"}
        for what, ref, low in (("its top", s.face(z=20), 20), ("a plane", (above, ""), 25)):
            step = primitives.make("box", ref, dict(box))
            s.doc.recompute()
            check("a box on %s" % what, step, (low, low + 5), (low + 6, low + 11))
        for what, on, low in (("its top", s.face(z=20), 20), ("a plane", (above, ""), 25)):
            ring = s.sketch(s.a, _circle(20, 15, 2), on=on)
            step = extrude.make(s.a, (ring, ""), {"operation": "new_body", "distance": 7})
            s.doc.recompute()
            check("an extrude from %s" % what, step, (low, low + 7), (low + 6, low + 13))
        foot = s.sketch(s.a, _circle(60, 15, 2))
        for what, ref, high in (("its top", s.face(z=20), 20), ("a plane", (above, ""), 25)):
            step = extrude.make(
                s.a,
                (foot, ""),
                {"operation": "new_body", "extent": "to_object", "extent_object": ref},
            )
            s.doc.recompute()
            check("an extrude up to %s" % what, step, (0, high), (0, high + 6))
        lines = Part.LineSegment(V(0, 0, 0), V(10, 0, 0)), Part.LineSegment(V(10, 0, 0), V(0, 5, 0))
        half = s.sketch(s.a, *lines, Part.LineSegment(V(0, 5, 0), V(0, 0, 0)), on=(above, ""))
        # a cone about the sketch's own H axis, 5 round: 5 below to 5 above the plane
        step = revolve.make([(half, "")], (half, "H_Axis"), {"operation": "new_body"})
        s.doc.recompute()
        check("a revolve on a plane", step, (20, 30), (26, 36))


CASES = (
    slanted_plane_and_axis,
    extrude_to_another_part,
    new_body_in_a_moved_part,
    followed_when_the_part_grows,
)


def main():
    for case in CASES:
        try:
            case()
        except Exception:
            said = traceback.format_exc()[-600:].replace("\n", " | ")
            _print(False, "%s: %s" % (case.__name__, said))
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    print("construct uses done %d" % _state["n"], flush=True)


if __name__ == "__main__":
    main()
