# SPDX-License-Identifier: LGPL-2.1-or-later
"""The loft and surface options of the parity round of 2026-12-22, in real FreeCAD without a
window (Fission180Tests/unit/test_loft_surface_parity_freecad.py runs it). Every size is worked
out by hand or summed finely from the formula of the shape, never read from the code.

Prints "loft surface parity OK|BAD <what>" and "loft surface parity done <n>".
"""

import math
import os
import re
import tempfile

import FreeCAD as App
import Part

V = App.Vector
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("loft surface parity %s %s" % ("OK" if ok else "BAD", what), flush=True)


def near(got, want, rel, what):
    _print(abs(got - want) <= rel * abs(want), "%s (%.5f, %.5f)" % (what, got, want))


def simpson(f, a, b, n=2000):
    h = (b - a) / n
    return h / 3 * sum((1 if i in (0, n) else 4 if i % 2 else 2) * f(a + i * h) for i in range(n + 1))


class Design:
    """A design built with the AI's steps, with the newest rules (as the dialogs build)."""

    def __init__(self, name, rules=None):
        from Fission180Tests.golden.builder import Builder
        from fission180.ai.ops import step_rules

        self.doc = App.newDocument(name)
        self.builder = Builder(self.doc)
        self.rules = rules or step_rules.RULES

    def __call__(self, op, **step):
        return self.builder.run(dict(step, op=op, rules=self.rules))

    def refused(self, op, **step):
        try:
            self(op, **step)
        except Exception as exc:
            return str(exc)
        return ""

    def close(self):
        App.closeDocument(self.doc.Name)


def solid_of(step):
    return step.Shape.Solids[0] if step.Shape.Solids else step.Shape


def farthest(shape, points):
    """The farthest any of the points lies from the skin of the shape."""
    skin = Part.makeCompound(shape.Faces)
    return max(skin.distToShape(Part.Vertex(p))[0] for p in points)


# -- a barrel: circles of radius 10 at z 0 and 40, arc rails bulging to radius 15 ------------------
R = 42.5  # through (10, 0), (15, 20), (10, 40): sag 5 on a half chord of 20
HALF = math.degrees(math.asin(20.0 / R))


def bulge(z):
    return 15.0 - R + math.sqrt(R * R - (z - 20.0) ** 2)


def barrel(d, rails=4):
    d("sf_curves", id="a", plane="XY", curves=[{"circle": [0, 0, 10]}])
    d("sf_curves", id="b", plane="XY", offset=40, curves=[{"circle": [0, 0, 10]}])
    right = {"arc": [15.0 - R, 20, R, -HALF, HALF]}
    left = {"arc": [R - 15.0, 20, R, 180 - HALF, 180 + HALF]}
    d("sf_curves", id="rx", plane="XZ", curves=[right, left])
    d("sf_curves", id="ry", plane="YZ", curves=[right, left])
    spots = [("rx", 15), ("ry", 15), ("rx", -15), ("ry", -15)][:rails]
    return [{"sketch": s, "at": [x, 20]} for s, x in spots]


def bulge_points(rails):
    ways = [(1, 0), (0, 1), (-1, 0), (0, -1)][:rails]
    return [V(x * bulge(z), y * bulge(z), z) for x, y in ways for z in range(1, 40, 3)]


def three_rails():
    want = simpson(lambda z: math.pi * bulge(z) ** 2, 0, 40)
    for count in (3, 4):
        d = Design("Rails%d" % count)
        rails = barrel(d, count)
        step = d("sf_loft", id="l", profiles=[{"profile": "a"}, {"profile": "b"}], rails=rails)
        s = solid_of(step)
        _print(s.isValid() and len(s.Faces) == 3, "%d rails: a valid solid of 3 faces" % count)
        near(s.Volume, want, 1e-5, "%d rails: the barrel's volume" % count)
        off = farthest(s, bulge_points(count))
        _print(off < 1e-3, "%d rails: they lie on it (%.6f mm off)" % (count, off))
        d.close()
    # a bulge on x only: every section an ellipse, half axes bulge(z) and 10
    d = Design("RailsOval")
    rails = barrel(d, 1)
    d("sf_curves", id="st", plane="YZ", curves=[{"line": [10, 0, 10, 40]}, {"line": [-10, 0, -10, 40]}])
    rails += [{"sketch": "st", "at": [10, 20]}, {"sketch": "st", "at": [-10, 20]}]
    rails.append({"sketch": "rx", "at": [-15, 20]})
    step = d("sf_loft", id="l", profiles=[{"profile": "a"}, {"profile": "b"}], rails=rails)
    want = simpson(lambda z: math.pi * 10 * bulge(z), 0, 40)
    near(solid_of(step).Volume, want, 1e-5, "4 rails: oval sections")
    d.close()


def _dome(d, angles, tip=20.0):
    """A circle r 20 on XY, a point at z `tip` and quarter ellipses up to it at `angles`."""
    d("sf_curves", id="c", plane="XY", curves=[{"circle": [0, 0, 20]}])
    d.doc.addObject("Part::Vertex", "Tip").Placement.Base = V(0, 0, tip)
    d.doc.recompute()
    rails = []
    for k, a in enumerate(angles):
        out = V(math.cos(math.radians(a)), math.sin(math.radians(a)), 0)
        points = [out * (20 * math.cos(math.radians(t))) + V(0, 0, tip * math.sin(math.radians(t)))
                  for t in range(0, 91)]
        curve = Part.BSplineCurve()
        curve.interpolate(points, InitialTangent=V(0, 0, 1), FinalTangent=out * -1.0)
        rail = d.doc.addObject("Part::Feature", "Rail%d" % k)
        rail.Shape = curve.toShape()
        rails.append((rail, "Edge1"))
    sketch = d.builder.objects["c"]
    return [(sketch, ""), (d.doc.getObject("Tip"), "Vertex1")], rails


def rails_to_a_point():
    """Rails that come together in a point: a dome is half a ball, 2 / 3 pi r^3, whichever way
    round it is lofted and with two, three or four rails."""
    from fission180 import loft

    ball = 2.0 / 3.0 * math.pi * 20.0**3
    for angles in ((0, 180), (0, 120, 240), (0, 90, 180, 270)):
        for turned in (False, True):
            d = Design("Dome")
            profiles, rails = _dome(d, angles)
            name = "%d rails to a point%s" % (len(angles), ", from it" if turned else "")
            s = loft.tool_shape(profiles[::-1] if turned else profiles, rails, [], {"guide": "rails"})
            _print(s.isValid() and len(s.Solids) == 1, "%s: a valid solid" % name)
            near(s.Volume, ball, 2e-4, "%s: half a ball" % name)
            if not turned:
                from fission180 import surface, surface_geom

                circle = profiles[0][0].Shape.Wires[0]
                paths = surface.rail_paths([r.Shape.Edges[0] for r, _n in rails])
                skin = surface_geom.loft_surface([circle, Part.Vertex(0, 0, 20)], {}, paths)
                near(skin.Area, 2 * math.pi * 400, 2e-3, "%s: the surface loft" % name)
            d.close()
    d = Design("DomeOff")
    profiles, rails = _dome(d, (0, 180))
    d.doc.getObject("Tip").Placement.Base = V(0, 0, 25)
    d.doc.recompute()
    why = ""
    try:
        loft.tool_shape(profiles, rails, [], {"guide": "rails"})
    except loft.LoftError as exc:
        why = str(exc)
    _print("does not reach the point" in why, "a rail that misses the point: %s" % why)
    d.close()


def rails_that_end_along_the_profile():
    """A circle to one tilted 49 degrees between two arcs, one of which arrives almost in the
    plane of the second circle: the loft holds on to both rails to the end."""
    from fission180 import curves
    from fission180 import surface_geom as geom

    a, b = (V(-6.0478, 0, 0), V(6.0478, 0, 0)), (V(-3.07792, 0, 10.15779), V(14.12097, 0, 29.55593))
    middle, way = (b[0] + b[1]) * 0.5, b[1] - b[0]
    second = Part.makeCircle(way.Length / 2, middle, V(way.z, 0, -way.x))
    rails = []
    for p, q, side in ((a[0], b[0], -3), (a[1], b[1], 3)):
        rails.append(curves.Path([Part.Arc(p, (p + q) * 0.5 + V(side, 0, 0), q).toShape()]))
    made = geom.loft_surface([Part.Wire(Part.makeCircle(6.0478)), Part.Wire(second)], {}, rails)
    off = max(made.distToShape(Part.Vertex(p))[0] for r in rails for p in r.wire().discretize(40))
    _print(made.isValid() and off < 5e-3, "rails that end along the profile (%.5f mm off)" % off)


def straight_profiles_and_rails():
    """Two straight profiles (not parallel) with two straight rails: the ruled surface between
    the rails, flat to the last digit. It rippled 0.23 mm off it at first."""
    from fission180 import curves
    from fission180 import surface_geom as geom

    def line(a, b):
        return Part.makeLine(V(*a), V(*b))

    profiles = [Part.Wire(line((0, 20, 20), (5, 0, 20))), Part.Wire(line((0, 40, 0), (10, 0, 0)))]
    edges = [line((0, 20, 20), (0, 40, 0)), line((5, 0, 20), (10, 0, 0))]
    ruled = Part.makeRuledSurface(*edges)
    third = line((2.5, 10, 20), (5, 20, 0))
    for name, rails in (("two", edges), ("three", edges + [third])):
        made = geom.loft_surface(profiles, {}, [curves.Path([e]) for e in rails])
        near(made.Area, ruled.Area, 1e-6, "%s straight rails: the ruled surface's area" % name)
        points = made.tessellate(0.01)[0]
        off = max(ruled.distToShape(Part.Vertex(p))[0] for p in points[:: max(1, len(points) // 200)])
        _print(off < 1e-5, "%s straight rails: on it (%.7f mm off)" % (name, off))


def one_and_two_rails_that_turn():
    """A square turned a quarter round between two arcs, r 20 and r 30: 100 x 25 x pi / 2. With
    the rules (and in designs) from before it stays the 3889 it was."""
    turn = 2500 * math.pi / 2
    for rules, want, tol in ((None, turn, 1e-5), (10, 3889.0, 1e-3)):
        d = Design("Turning", rules)
        d("sketch", id="s1", plane="XY", geometry=[{"rect": [20, -5, 30, 5]}])
        d("sketch", id="s2", plane="YZ", geometry=[{"rect": [-5, 20, 5, 30]}])
        d("sf_curves", id="r", plane="XZ",
          curves=[{"arc": [0, 0, 30, 0, 90]}, {"arc": [0, 0, 20, 0, 90]}])
        rails = [{"sketch": "r", "at": [a, a]} for a in (30 / math.sqrt(2), 20 / math.sqrt(2))]
        step = d("sf_loft", id="l", profiles=[{"profile": "s1"}, {"profile": "s2"}], rails=rails)
        name = "two rails that turn, rules %s" % (rules or "now")
        near(solid_of(step).Volume, want, tol, name)
        one = d("sf_surface", id="w", kind="loft", refs2=rails,
                refs=[{"sketch": "s1"}, {"sketch": "s2"}])
        near(one.Shape.Area, 40 * 25 * math.pi / 2, 1e-5 if rules is None else 0.02,
             "%s: the surface loft's area" % name)
        d.close()


def rails_edit_and_reopen():
    from fission180 import loft

    d = Design("RailsKeep")
    rails = barrel(d, 4)
    step = d("sf_loft", id="l", profiles=[{"profile": "a"}, {"profile": "b"}], rails=rails)
    volume = solid_of(step).Volume
    path = os.path.join(tempfile.mkdtemp(), "rails.FCStd")
    d.doc.saveAs(path)
    d.close()
    doc = App.openDocument(path)
    step = [o for o in doc.Objects if loft.is_own(o)][0]
    step.touch()
    doc.recompute()
    near(step.Shape.Volume, volume, 1e-9, "rails: the same after save, open and recompute")
    profiles, rail_refs, _line, options = loft.read(step)
    _print(len(profiles) == 2 and len(rail_refs) == 4, "rails: the step gives its picks back")
    # one rail taken away again: 3 rails, the same barrel
    step = loft.update(step, rail_refs=rail_refs[:3])
    doc.recompute()
    want = simpson(lambda z: math.pi * bulge(z) ** 2, 0, 40)
    near(step.Shape.Volume, want, 1e-5, "rails: an edit to 3 rails")
    step = loft.update(step, options={"start_condition": "direction", "end_condition": "direction"})
    doc.recompute()
    _print(step.Shape.isValid(), "rails: Direction at both ends with 3 rails is a valid solid")
    off = farthest(step.Shape, bulge_points(3)[3:10])
    _print(off < 1e-2, "rails: Direction leaves the rails in the middle (%.6f mm off)" % off)
    slope = _slope_at(step.Shape, 0.01)
    _print(abs(slope) < 0.02, "rails: Direction leaves the profile square to it (%.4f)" % slope)
    App.closeDocument(doc.Name)


def _slope_at(shape, z):
    """How fast the radius of the shape grows with z, near z, at y = 0."""
    radii = []
    for h in (z, 2 * z):
        cut = Part.makeLine(V(0, 0, h), V(60, 0, h)).common(shape)
        radii.append(cut.BoundBox.XMax)
    return (radii[1] - radii[0]) / z


def rails_refused():
    d = Design("RailsBad")
    barrel(d, 4)
    d("sf_curves", id="off", plane="YZ", curves=[{"line": [14, 0, 14, 40]}])
    three = [{"sketch": "rx", "at": [15, 20]}, {"sketch": "rx", "at": [-15, 20]}]
    why = d.refused(
        "sf_loft", id="l", profiles=[{"profile": "a"}, {"profile": "b"}],
        rails=three + [{"sketch": "off", "at": [14, 20]}],
    )
    _print("Rail 3 does not touch profile 1" in why, "rails: one that misses is named: " + why[:80])
    left = [o for o in d.doc.Objects if getattr(o, "Fission180Type", "") == "Loft"]
    _print(not left, "rails: a refused loft leaves nothing")
    d.close()


# -- rings: circles of radius 5 round a circle of radius 30 ----------------------------------------
TORUS = 2 * math.pi**2 * 30 * 25


def ring(d, r=5, hole=0):
    names = []
    for name, plane, x in (("p0", "XZ", 30), ("p1", "YZ", 30), ("p2", "XZ", -30), ("p3", "YZ", -30)):
        circles = [{"circle": [x, 0, r]}] + ([{"circle": [x, 0, hole]}] if hole else [])
        d("sf_curves", id=name, plane=plane, curves=circles)
        names.append({"profile": name, "region": [x + (r + hole) / 2.0, 0]} if hole else {"profile": name})
    return names


def closed_with_guides():
    from fission180 import loft

    for count in (1, 2, 3, 4):
        d = Design("Ring%d" % count)
        profiles = ring(d)
        d("sf_curves", id="mid", plane="XY", curves=[{"circle": [0, 0, 35]}, {"circle": [0, 0, 25]}])
        d("sf_curves", id="up", plane="XY", offset=5, curves=[{"circle": [0, 0, 30]}])
        d("sf_curves", id="down", plane="XY", offset=-5, curves=[{"circle": [0, 0, 30]}])
        rails = [
            {"sketch": "mid", "at": [35, 0]}, {"sketch": "up", "at": [30, 0]},
            {"sketch": "mid", "at": [25, 0]}, {"sketch": "down", "at": [30, 0]},
        ][:count]
        s = solid_of(d("sf_loft", id="l", profiles=profiles, rails=rails, closed=True))
        _print(s.isValid(), "closed, %d rails: valid" % count)
        near(s.Volume, TORUS, 2e-5, "closed, %d rails: a torus" % count)
        points = []
        for k in range(12):
            a = 0.2 + k * math.pi / 6
            for radius, z in ((35, 0), (30, 5), (25, 0), (30, -5))[:count]:
                points.append(V(radius * math.cos(a), radius * math.sin(a), z))
        off = farthest(s, points)
        _print(off < 1e-3, "closed, %d rails: they lie on it (%.6f mm off)" % (count, off))
        d.close()
    d = Design("RingLine")
    profiles = ring(d)
    d("sf_curves", id="line", plane="XY", curves=[{"circle": [0, 0, 30]}])
    s = solid_of(d("sf_loft", id="l", profiles=profiles, centerline="line", closed=True))
    near(s.Volume, TORUS, 2e-5, "closed along a centerline: a torus")
    _print(s.isValid(), "closed along a centerline: valid")
    d.close()
    d = Design("RingTube")
    profiles = ring(d, 5, 3)
    d("sf_curves", id="line", plane="XY", curves=[{"circle": [0, 0, 30]}])
    s = solid_of(d("sf_loft", id="l", profiles=profiles, centerline="line", closed=True))
    near(s.Volume, 2 * math.pi**2 * 30 * (25 - 9), 3e-5, "closed along a centerline: a hollow ring")
    d.close()
    d = Design("RingOpenLine")
    profiles = ring(d)
    d("sf_curves", id="line", plane="XY", curves=[{"arc": [0, 0, 30, 0, 270]}])
    why = d.refused("sf_loft", id="l", profiles=profiles, centerline="line", closed=True)
    _print("centerline is open" in why, "closed: an open centerline is refused: " + why[:90])
    why = d.refused(
        "sf_loft", id="l", profiles=profiles, closed=True, rails=[{"sketch": "line", "at": [0, 30]}]
    )
    _print("Rail 1" in why, "closed: an open rail is refused: " + why[:90])
    d.close()


def _crease(shape):
    """The corner (degrees) the ring's outside turns at the first profile (angle 0)."""
    step = 1e-3
    radii = {}
    for k in (-2, -1, 1, 2):
        a = k * step
        out = V(math.cos(a), math.sin(a), 0)
        radii[k] = max(v.Point.Length for v in Part.makeLine(out * 30, out * 45).common(shape).Vertexes)
    before, after = (radii[-1] - radii[-2]) / step, (radii[2] - radii[1]) / step
    return math.degrees(math.atan(before / 35.0) - math.atan(after / 35.0))


def closed_is_smooth():
    from fission180 import loft

    d = Design("Close")
    step = d("sf_loft", id="l", profiles=ring(d), closed=True)
    got = _crease(solid_of(step))
    _print(abs(got) < 0.1, "closed: no corner at the first profile (%.4f degrees)" % got)
    _print(solid_of(step).isValid() and loft.is_own(step), "closed: valid, Fission 180's own step")
    d.close()
    d = Design("CloseOld", rules=8)  # a design from before: it keeps the shape it had
    step = d("sf_loft", id="l", profiles=ring(d), closed=True)
    old = _crease(solid_of(step))
    volume = solid_of(step).Volume
    _print(abs(old) > 5, "closed, made before: its corner stays (%.2f degrees)" % old)
    _print(loft.read(step)[3]["smooth_close"] is False, "closed, made before: known as such")
    step = loft.update(step, options={"merge": False})
    d.doc.recompute()
    near(step.Shape.Volume, volume, 1e-9, "closed, made before: an edit keeps its shape")
    d.close()


# -- start points -------------------------------------------------------------------------------------
SQUARE = {"polyline": [[10, 10], [-10, 10], [-10, -10], [10, -10], [10, 10]]}


def squares(d):
    d("sf_curves", id="a", plane="XY", curves=[SQUARE])
    d("sf_curves", id="b", plane="XY", offset=40, curves=[SQUARE])
    return [{"profile": "a"}, {"profile": "b"}]


# Corner k of the lower square to corner k + 1 of the upper one: the section at share t of the
# height is the square turned and shrunk to 400 ((1 - t)^2 + t^2) mm2; summed over 40 mm:
TWISTED = 40 * 400 * 2.0 / 3.0


def start_points():
    from fission180 import loft

    d = Design("Start")
    profiles = squares(d)
    s = solid_of(d("sf_loft", id="l", profiles=profiles, start_points=[[10, 10], [10, 10]]))
    near(s.Volume, 16000, 1e-9, "start points on the same corner: a straight prism")
    d.close()
    d = Design("StartTurn")
    profiles = squares(d)
    step = d("sf_loft", id="l", profiles=profiles, start_points=[[10, 10], [-10, 10]])
    s = solid_of(step)
    near(s.Volume, TWISTED, 1e-6, "start points a corner apart: a quarter twist")
    _print(s.isValid() and len(s.Faces) == 6, "start points: valid, 4 sides and 2 ends")
    got = loft.read(step)[3]["start_points"]
    _print(got is not None and len(got) == 2, "start points: the step gives them back (%s)" % got)
    # the sketch below made bigger: the start stays on its corner
    path = os.path.join(tempfile.mkdtemp(), "start.FCStd")
    d.doc.saveAs(path)
    d.close()
    doc = App.openDocument(path)
    step = [o for o in doc.Objects if loft.is_own(o)][0]
    step.touch()
    doc.recompute()
    near(step.Shape.Volume, TWISTED, 1e-6, "start points: the same after save, open, recompute")
    step = loft.update(step, options={"start_points": None})
    doc.recompute()
    near(step.Shape.Volume, 16000, 1e-9, "start points: taken away again, a prism")
    App.closeDocument(doc.Name)
    # half way along a side
    d = Design("StartHalf")
    profiles = squares(d)
    step = d("sf_loft", id="l", profiles=profiles, start_points=[[10, 0], [0, 10]])
    near(solid_of(step).Volume, TWISTED, 1e-6, "start points on the middles of two sides: the same twist")
    d.close()
    # with a centerline (straight): still the quarter twist
    d = Design("StartLine")
    profiles = squares(d)
    d("sf_curves", id="c", plane="XZ", curves=[{"line": [0, 0, 0, 40]}])
    step = d("sf_loft", id="l", profiles=profiles, centerline="c", start_points=[[10, 10], [-10, 10]])
    near(solid_of(step).Volume, TWISTED, 1e-5, "start points with a centerline")
    d.close()


def start_follows_the_sketch():
    from fission180 import loft

    d = Design("StartEdit")
    d("sf_curves", id="a", plane="XY", curves=[SQUARE])
    d("sf_curves", id="b", plane="XY", offset=40, curves=[SQUARE])
    step = d("sf_loft", id="l", profiles=[{"profile": "a"}, {"profile": "b"}],
             start_points=[[10, 10], [-10, 10]])
    for name in ("a", "b"):
        sketch = d.builder.objects[name]
        geo = []
        for g in sketch.Geometry:
            g = g.copy()
            geo.append(Part.LineSegment(g.StartPoint * 2.0, g.EndPoint * 2.0))
        sketch.deleteAllGeometry()
        sketch.addGeometry(geo, False)
    d.doc.recompute()
    step = [o for o in d.doc.Objects if loft.is_own(o)][0]
    near(step.Shape.Volume, 4 * TWISTED, 1e-6, "start points: both sketches twice as big, the same corners")
    d.close()


# -- the surface loft --------------------------------------------------------------------------------
def surface_lofts():
    d = Design("SurfaceRails")
    rails = barrel(d, 4)
    step = d("sf_surface", id="l", kind="loft",
             refs=[{"sketch": "a", "at": [10, 0]}, {"sketch": "b", "at": [10, 0]}], refs2=rails)
    want = simpson(
        lambda z: 2 * math.pi * bulge(z) * math.sqrt(1 + ((z - 20) ** 2) / (R * R - (z - 20) ** 2)), 0, 40
    )
    near(step.Shape.Area, want, 1e-4, "surface loft, 4 rails: the barrel's side")
    _print(step.Shape.isValid() and not step.Shape.Solids, "surface loft, 4 rails: a valid surface")
    d.close()
    d = Design("SurfaceRing")
    ring(d)
    d("sf_curves", id="line", plane="XY", curves=[{"circle": [0, 0, 30]}])
    refs = [{"sketch": n, "at": [x, 0]} for n, x in (("p0", 35), ("p1", 35), ("p2", -35), ("p3", -35))]
    step = d("sf_surface", id="l", kind="loft", refs=refs, refs3=[{"sketch": "line", "at": [30, 0]}],
             options={"guide": "centerline", "closed": True})
    near(step.Shape.Area, 4 * math.pi**2 * 30 * 5, 1e-4, "surface loft, closed along a line: a torus")
    d.close()
    d = Design("SurfaceStart")
    squares(d)
    refs = [{"sketch": n, "at": [10, 0], "chain": True} for n in ("a", "b")]
    step = d("sf_surface", id="l", kind="loft", refs=refs,
             options={"start_points": [[10, 10, 0], [-10, 10, 40]]})
    solid = Part.makeSolid(Part.makeShell(
        step.Shape.Faces + [Part.Face(Part.Wire(Part.sortEdges(d.builder.objects[n].Shape.copy().Edges)[0]))
                            for n in ("a", "b")]))
    near(abs(solid.Volume), TWISTED, 1e-5, "surface loft, start points: the quarter twist")
    twisted = step.Shape.Area
    step = d("sf_surface_edit", target="l", set={"start_points": [[10, 10, 0], [10, 10, 40]]})
    near(step.Shape.Area, 4 * 20 * 40, 1e-9, "surface loft, start points edited: straight sides")
    step = d("sf_surface_edit", target="l", set={"start_points": [[10, 10, 0], [-10, 10, 40]]})
    near(step.Shape.Area, twisted, 1e-9, "surface loft, start points edited back")
    d.close()


# -- Patch: Tangency Weight -------------------------------------------------------------------------
def dome(weight, r=10.0, slope=1.0):
    """The volume under the patch on a round rim of radius r whose wall leans in with `slope`:
    at x = the share of the radius its slope is slope * c x / sqrt(1 + (c^2 - 1) x^2), c = 2 w."""
    c = 2.0 * weight

    def tilt(x):
        return slope * c * x / math.sqrt(1 + (c * c - 1) * x * x)

    # volume = the sum over x of pi (r x)^2 * (how much height is lost at x) = pi r^3 int x^2 tilt
    return math.pi * r**3 * simpson(lambda x: x * x * tilt(x), 0, 1, 4000)


def cone_wall(d):
    """A cone's side from radius 15 at z 0 to radius 10 at z 5 (45 degrees), a surface."""
    d("sf_curves", id="s", plane="XZ", curves=[{"line": [15, 0, 10, 5]}])
    return d("sf_surface", id="w", kind="revolve", refs=[{"sketch": "s", "at": [12.5, 2.5]}],
             refs2=[{"axis": "Z"}], options={"type": "full", "angle": 360})


def rim(shape, z):
    return [
        "Edge%d" % (i + 1)
        for i, e in enumerate(shape.Edges)
        if all(abs(p.z - z) < 1e-6 for p in e.discretize(5))
    ]


def patch_weight():
    from fission180 import bodies, surface
    from fission180 import surface_geom as geom

    frustum = math.pi * 5 / 3.0 * (225 + 150 + 100)
    disc = Part.Face(Part.Wire(Part.makeCircle(15)))
    d = Design("Weight")
    wall = cone_wall(d)
    refs = {"refs": [(wall, n) for n in rim(wall.Shape, 5)]}
    step = None
    for weight in (0.5, 0.25, 0.1, 1.0, 2.0):
        options = {"continuity": "tangent", "weight": weight}
        step = surface.build("patch", refs, options, step)
        d.doc.recompute()
        _print(step.Shape.isValid() and "Invalid" not in step.State, "weight %g: valid" % weight)
        solid, _open = geom.stitch([step.Shape, wall.Shape, disc], 0.01)
        _print(len(solid.Solids) == 1 and solid.isValid(), "weight %g: Stitch closes it" % weight)
        # (as Properties measures it: OpenCASCADE's own is 0.3 % off for the sharp turn at 0.1)
        from fission180 import mass_exact

        volume = mass_exact.volume(solid)
        near(volume, frustum + dome(weight), 5e-5, "weight %g: the dome's volume" % weight)
        c = 2 * weight
        worst = 0.0
        for x in (0.0, 0.3, 0.6, 0.9, 0.95, 0.98, 0.995):
            line = Part.makeLine(V(10 * x, 0, 4.9), V(10 * x, 0, 40))
            top = max(v.Z for v in line.section(step.Shape).Vertexes)
            want = 5 + 10 * simpson(lambda y: c * y / math.sqrt(1 + (c * c - 1) * y * y), x, 1, 400)
            worst = max(worst, abs(top - want))
        _print(worst < 1e-3, "weight %g: its height all the way (%.6f mm off)" % (weight, worst))
    # saved, opened, a parameter in the box
    step.setExpression("Weight", "0.5 * 2")
    path = os.path.join(tempfile.mkdtemp(), "weight.FCStd")
    d.doc.recompute()
    d.doc.saveAs(path)
    d.close()
    doc = App.openDocument(path)
    step = [o for o in doc.Objects if surface.kind_of(o) == "patch"][0]
    step.touch()
    doc.recompute()
    top = max(v.Z for v in Part.makeLine(V(0, 0, 0), V(0, 0, 40)).section(step.Shape).Vertexes)
    near(top, 5 + 10 * 2 / 3.0, 1e-4, "weight: a formula, after save and open")
    # a design from before: its greyed weight did nothing, and still does
    step.setExpression("Weight", None)
    meta = bodies.load_meta(step, surface.META)
    options = dict(meta["options"])
    options.pop("weighted")
    bodies.save_meta(step, surface.META, dict(meta, options=options))
    step.Weight = 1.5
    step.touch()
    doc.recompute()
    top = max(v.Z for v in Part.makeLine(V(0, 0, 0), V(0, 0, 40)).section(step.Shape).Vertexes)
    near(top, 10, 1e-4, "weight: a patch from before keeps its shape")
    App.closeDocument(doc.Name)


def patch_weight_per_edge():
    from fission180 import surface

    # four walls leaning in 30 degrees round a 20 x 20 opening
    d = Design("WeightEdges")
    out = 10 + 5 * math.sqrt(3)
    d("sf_curves", id="lo", plane="XY", curves=[{"polyline": [[out, out], [-out, out], [-out, -out], [out, -out], [out, out]]}])
    d("sf_curves", id="hi", plane="XY", offset=5, curves=[SQUARE])
    wall = d("sf_surface", id="w", kind="loft",
             refs=[{"sketch": "lo", "at": [out, 0]}, {"sketch": "hi", "at": [10, 0]}])
    names = rim(wall.Shape, 5)
    refs = {"refs": [(wall, n) for n in names]}
    base = {"continuity": "tangent", "group_edges": False, "edge_continuity": ["tangent"] * 4}

    def height(step, x, y):
        return max(v.Z for v in Part.makeLine(V(x, y, 0), V(x, y, 40)).section(step.Shape).Vertexes)

    step = surface.build("patch", refs, dict(base, edge_weight=[0.5] * 4))
    d.doc.recompute()
    even = {p: height(step, *p) for p in ((6, 0), (-6, 0), (0, 6), (0, -6), (0, 0))}
    k = [i for i, n in enumerate(names) if wall.Shape.getElement(n).CenterOfMass.x > 9][0]
    weights = [0.5] * 4
    weights[k] = 2.0
    step = surface.build("patch", refs, dict(base, edge_weight=weights), step)
    d.doc.recompute()
    got = {p: height(step, *p) for p in even}
    rise = {p: got[p] - even[p] for p in even}
    _print(step.Shape.isValid(), "weight per edge: valid")
    _print(rise[(6, 0)] > 3 * max(abs(rise[(-6, 0)]), 1e-3) and rise[(6, 0)] > 0.05,
           "weight per edge: fuller beside the edge with weight 2 (%.3f), not across (%.3f)"
           % (rise[(6, 0)], rise[(-6, 0)]))
    near(rise[(0, 6)], rise[(0, -6)], 1e-2, "weight per edge: the same on the two sides beside")
    _kind, _refs, options = surface.read(step)
    _print(options["edge_weight"] == weights, "weight per edge: read back")
    d.close()


def _rim_bend(face, radius, z):
    """(largest turn from the ball's normal in degrees, [curvatures]) round the rim of a cap of
    the ball of r 20 whose rim is a circle of `radius` at height z round the Z axis."""
    surface = face.Surface
    below = math.sqrt(400 - radius * radius)
    turn, bends = 0.0, []
    for k in range(24):
        a = 2 * math.pi * k / 24
        u, v = surface.parameter(V(radius * math.cos(a), radius * math.sin(a), z))
        p, n = surface.value(u, v), surface.normal(u, v)
        angle = n.getAngle(V(p.x, p.y, p.z - z + below))
        turn = max(turn, math.degrees(min(angle, math.pi - angle)))
        bends += [abs(surface.curvature(u, v, way)) for way in ("Max", "Min")]
    return turn, bends


def patch_weight_keeps_the_bend():
    """Curvature with a Tangency Weight, the part that needs no new FreeCAD: a cap of a ball of
    r 20 (what a Curvature patch on a ball's opening is) given other weights keeps the ball's
    direction and its bend, 1 / 20, all round the rim; its height
    is the cap's 4 times 2 c / (c + 1), c = 2 w."""
    from fission180 import surface_patch_weight as rule

    high = 20 - 16.0  # (rim r 12: 16 above the ball's middle)
    side = [-13.5 + 27 * k / 80.0 for k in range(81)]
    grid = [[V(x, y, math.sqrt(400 - x * x - y * y) - 16) for y in side] for x in side]
    ball = Part.BSplineSurface()
    ball.interpolate(grid)
    cap = ball.toShape().common(Part.makeCylinder(12, 40, V(0, 0, -20))).Faces[0]
    for weight in (0.25, 0.4, 1.0, 2.0):
        edges = [(e, weight) for e in cap.Edges]
        made = rule.weighted(cap, (V(), V(0, 0, 1)), None, edges, V(0, 0, 1), True)
        turn, bends = _rim_bend(made, 12, 0.0)
        off = max(abs(b * 20 - 1) for b in bends)
        _print(made.isValid() and turn < 0.02, "bend, weight %g: tangent (%.4f deg)" % (weight, turn))
        _print(off < 0.02, "bend, weight %g: 1 / 20 all round (%.2f %% off)" % (weight, 100 * off))
        c = 2 * weight
        near(made.Surface.value(*made.Surface.parameter(V(0, 0, high))).z, high * 2 * c / (c + 1),
             2e-3, "bend, weight %g: its height" % weight)


def patch_curvature_is_reached_or_refused():
    """Continuity Curvature through the Patch command: the opening of a ball is closed with the
    ball's bend, or refused in words, with every weight. The plain FreeCAD 1.1.4 ignores the
    setting; with core patch 14 OpenCASCADE takes it and bulges to 28.7 where 20 is right, bent
    not at all like the ball at the rim (2026-12-22). The measure that tells (_bend_off): the
    ball's own cap goes on exactly, a Tangent patch does not."""
    from fission180 import surface
    from fission180 import surface_core as core
    from fission180 import surface_geom as geom

    d = Design("WeightBend")
    zone = Part.makeSphere(20).common(Part.makeBox(60, 60, 14, V(-30, -30, 2)))
    zone = [f for f in zone.Faces if type(f.Surface).__name__ == "Sphere"][0]
    wall = d.doc.addObject("Part::Feature", "Zone")
    wall.Shape = zone
    names = rim(zone, 16)
    around = [(zone.getElement(n), zone) for n in names]
    cap = Part.makeSphere(20).common(Part.makeBox(60, 60, 10, V(-30, -30, 16)))
    cap = [f for f in cap.Faces if type(f.Surface).__name__ == "Sphere"][0]
    off = geom._bend_off(cap, around)
    _print(off < 1e-6, "bend: the ball's own cap goes on as the ball (%.2g off)" % off)
    refs = {"refs": [(wall, n) for n in names]}
    step = surface.build("patch", refs, {"continuity": "tangent"})
    d.doc.recompute()
    off = geom._bend_off(step.Shape.Faces[0], around)
    _print(0.2 < off < 0.5, "bend: a Tangent patch bends otherwise (%.2f off)" % off)
    for weight in (0.5, 1.0, 2.0):
        why, face = "", None
        try:
            step = surface.build("patch", refs, {"continuity": "curvature", "weight": weight})
            d.doc.recompute()
            if "Invalid" in step.State:
                why = step.getStatusString()
            else:
                face = step.Shape.Faces[0]
        except core.SurfaceError as exc:
            why = str(exc)
        good = "Curvature continuity cannot be reached" in why and "Tangent" in why
        if face is not None:
            turn, bends = _rim_bend(face, 12, 16.0)
            good = turn < 0.5 and max(abs(b * 20 - 1) for b in bends) < 0.2
        _print(good, "bend, weight %g: reached or refused: %s" % (weight, why[:90] or "reached"))
    d.close()


def patch_weight_with_interior():
    """The weight and interior points or a rail: the patch still goes through them, still leaves
    the walls (45 degrees) in their direction, and is fuller with a bigger weight."""
    from fission180 import surface_geom as geom

    d = Design("WeightHeld")
    wall = cone_wall(d)
    side = [f for f in wall.Shape.Faces][0]
    edge = [wall.Shape.getElement(n) for n in rim(wall.Shape, 5)]
    spot = V(3, 1, 9.0)
    curve = Part.BSplineCurve()
    curve.interpolate([V(-4, -3, 8), V(-3.5, 0, 8.6), V(-4, 3, 8)])
    rail = curve.toShape()

    def height(shape, x, y):
        return max(v.Z for v in Part.makeLine(V(x, y, 0), V(x, y, 40)).section(shape).Vertexes)

    tops = []
    for weight in (0.25, 0.5, 1.0, 2.0):
        boundary = [(e, side, None, None) for e in edge]
        made = geom.patch(boundary, "tangent", [rail], [Part.Vertex(spot)], False, weight)
        name = "weight %g with a point and a rail" % weight
        _print(made.isValid(), "%s: valid" % name)
        off = made.distToShape(Part.Vertex(spot))[0]
        _print(off < 2e-3, "%s: through the point (%.5f mm off)" % (name, off))
        off = max(made.distToShape(Part.Vertex(p))[0] for p in rail.discretize(9))
        _print(off < 5e-3, "%s: along the rail (%.5f mm off)" % (name, off))
        turn = max(math.degrees(geom._tangency_off(f, [(e, side) for e in edge])) for f in made.Faces)
        _print(turn < 1.0, "%s: the walls' direction (%.3f degrees off)" % (name, turn))
        tops.append(height(made, 7, -6))
    _print(tops[0] < min(tops[1:]) - 0.02, "flatter beside them with a small weight: %s" % tops)
    d.close()


def patch_weight_refused():
    from fission180 import surface
    from fission180 import surface_core as core

    d = Design("WeightBad")
    wall = cone_wall(d)
    refs = {"refs": [(wall, n) for n in rim(wall.Shape, 5)]}
    for weight in (0, 0.05, 2.5, -1):
        why = ""
        try:
            surface.build("patch", refs, {"continuity": "tangent", "weight": weight})
        except core.SurfaceError as exc:
            why = str(exc)
        _print("0.1 to 2.0" in why, "weight %g is refused: %s" % (weight, why))
    d.close()


# -- Patch: a rail it cannot reach with the usual filling -------------------------------------------
def _curve(*points):
    curve = Part.BSplineCurve()
    curve.interpolate([V(*p) for p in points])
    return [curve.toShape()]


def _lines(*points):
    return Part.makePolygon([V(*p) for p in points]).Edges


PATCH_SQUARE = ((0, 0, 0), (20, 0, 0), (20, 20, 0), (0, 20, 0), (0, 0, 0))
PATCH_ELL = ((0, 0, 0), (30, 0, 0), (30, 10, 0), (10, 10, 0), (10, 30, 0), (0, 30, 0), (0, 0, 0))


def patch_goes_through_its_rail():
    """OpenCASCADE's filling came back whole (isValid) and up to 0.4 mm beside its inner curve, with
    no word (2026-12-30): a rail out of a corner of the boundary, one with corners of its own, one
    close beside an edge. What can be held is held, the rest is said at the step, and a patch that
    holds its rails stays what it was: one filling, made as always."""
    from fission180 import surface
    from fission180 import surface_geom as geom

    said_by = lambda step: getattr(step, "Fission180Warning", "")
    d = Design("Rail")

    def held(name, lines):
        obj = d.doc.addObject("Part::Feature", name)
        obj.Shape = Part.makeCompound(lines)
        return [(obj, "Edge%d" % (i + 1)) for i in range(len(obj.Shape.Edges))]

    def patched(name, rim, rail, step=None):
        refs = {"refs": held("Rim", rim), "refs2": held("Rail", rail)}
        step = surface.build("patch", refs, {"continuity": "connected"}, step)
        d.doc.recompute()
        _print(step.Shape.isValid() and "Invalid" not in step.State, "%s: valid" % name)
        _print(len(step.Shape.Faces) == 1, "%s: one face" % name)
        off = farthest(step.Shape, [p for e in rim for p in e.discretize(41)])
        _print(off < 1e-6, "%s: the boundary is kept (%.7f mm off)" % (name, off))
        return step, farthest(step.Shape, [p for e in rail for p in e.discretize(121)])

    corner = _curve((0, 0, 0), (10, 10, 4), (20, 20, 0))
    ways = (
        ("a rail from corner to corner", PATCH_SQUARE, corner, 4),
        ("a rail across the corner of an L", PATCH_ELL, _curve((0, 0, 0), (5, 5, 2), (10, 10, 0)), 2),
        (
            "a curve close to a side",
            PATCH_SQUARE,
            _curve((1, 0.6, 0.2), (10, 0.6, 0.4), (19, 0.6, 0.2)),
            0,
        ),
    )
    for name, rim, rail, top in ways:
        step, off = patched(name, _lines(*rim), rail)
        _print(off < 0.01, "%s: the patch goes through it (%.4f mm off)" % (name, off))
        _print(said_by(step) == "", "%s: nothing to say (%s)" % (name, said_by(step)))
        if top:  # (the L's sank 2 mm under its flat boundary, the square's a quarter)
            heights = [p.z for p in step.Shape.tessellate(0.02)[0]]
            text = "%s: no waves (%.2f to %.2f)" % (name, min(heights), max(heights))
            _print(min(heights) > -0.02 and max(heights) < top + 0.02, text)

    # the same rail in a square of 100 mm: refused as broken with the usual filling
    big = [[(5 * x, 5 * y, 5 * z) for x, y, z in line] for line in (PATCH_SQUARE, ((0, 0, 0), (10, 10, 4), (20, 20, 0)))]
    step, off = patched("a long rail from corner to corner", _lines(*big[0]), _curve(*big[1]))
    _print(off < 0.03, "a long rail from corner to corner: made (%.4f mm off)" % off)
    text = said_by(step)
    _print("up to 0.02 mm" in text, "a long rail from corner to corner: the step says it (%s)" % text)

    # corners of its own: no smooth surface has them, so the patch is as near as it gets and says so
    bent = _lines((0, 10, 0), (7, 10, 3), (13, 10, 3), (20, 10, 0))
    step, off = patched("a rail with corners", _lines(*PATCH_SQUARE), bent)
    _print(0.01 < off < 0.03, "a rail with corners: nearer than 0.048 mm (%.4f)" % off)
    text = said_by(step)
    _print("%.2f mm" % off in text, "a rail with corners: the step says it (%s)" % text)
    # another rail in the same step: the word goes
    step.touch()
    refs = {"refs": held("Rim", _lines(*PATCH_SQUARE)), "refs2": held("Rail", corner)}
    step = surface.build("patch", refs, {"continuity": "connected"}, step)
    d.doc.recompute()
    _print(
        said_by(step) == "", "a rail that is reached: nothing to say any more (%s)" % said_by(step)
    )

    # patches that hold their rails: one filling each, as before
    made, real = [], Part.BRepOffsetAPI.MakeFilling

    class Api:
        def MakeFilling(self, *args, **more):
            made.append(more)
            return real(*args, **more)

    class Watched:
        BRepOffsetAPI = Api()

        def __getattr__(self, name):
            return getattr(Part, name)

    circle = [Part.makeCircle(10)]
    good = (
        (
            "an arch over a circle",
            circle,
            [Part.Arc(V(-10, 0, 0), V(0, 0, 4), V(10, 0, 0)).toShape()],
            [],
        ),
        (
            "a rail from side to side",
            _lines(*PATCH_SQUARE),
            _curve((0, 10, 0), (10, 10, 5), (20, 10, 0)),
            [],
        ),
        ("a point", circle, [], [V(2, 3, 2)]),
        ("a ring", circle, [Part.makeCircle(5, V(0, 0, 3))], []),
    )
    geom.Part = Watched()
    try:
        for name, rim, rail, points in good:
            made.clear()
            geom.patch([(e, None) for e in rim], "connected", rail, points)
            _print(made == [{}], "%s: filled once, as always (%s)" % (name, made))
        Watched.Vertex = lambda self, *_args: Part.makeLine(V(), V())  # (raises, as OpenCASCADE may)
        whole = geom.patch([(e, None) for e in circle], "connected", good[3][2]).isValid()
        _print(whole, "a patch that cannot be measured is made all the same")
    finally:
        geom.Part = Part
    d.close()


def patch_rail_of_another_loop():
    """Two loops in one Patch: a rail of the one says nothing of the other."""
    from fission180 import surface_geom as geom

    one, two = Part.makeCircle(10), Part.makeCircle(10, V(40, 0, 0))
    rail = Part.Arc(V(-10, 0, 0), V(0, 0, 4), V(10, 0, 0)).toShape()
    beside = []
    made = geom.patch([(one, None), (two, None)], "connected", [rail], beside=beside)
    _print(made.isValid() and len(made.Faces) == 2, "two loops, a rail in one: two faces")
    said = [round(off, 4) for off in beside]
    _print(len(said) == 2 and max(said) < 5e-3, "two loops, a rail in one: held (%s mm off)" % said)


def patch_saved_beside_its_rail():
    """A design from before 2026-12-30: a prism on a square standing on its corner, its lid a patch
    0.3 mm beside a rail from corner to corner, stitched to a solid with a fillet and a shell on it.
    Opened and computed again it stays as it is (a 1 mm wall does not stand the bend of the closer
    lid at the corners: the shell came out broken); its lid's dialog brings it closer."""
    from fission180 import bodies, shell_rescue, surface, timeline_ops
    from fission180 import configurations as conf

    shell_rescue.watch()  # (as in the program)
    d = Design("RailSaved")
    square = [[14, 0], [0, 14], [-14, 0], [0, -14], [14, 0]]
    d("sf_curves", id="low", plane="XY", curves=[{"polyline": square}])
    d("sf_curves", id="high", plane="XY", offset=10, curves=[{"polyline": square}])
    turn = math.degrees(math.asin(14 / 26.5))  # (an arc 4 high on a chord of 28)
    d("sf_curves", id="rail", plane="XZ", curves=[{"arc": [0, -12.5, 26.5, 90 - turn, 90 + turn]}])
    walls = {"refs": [{"sketch": "low", "at": [7, 7]}], "options": {"distance": 10}}
    d("sf_surface", id="walls", kind="extrude", **walls)
    d("sf_surface", id="floor", kind="patch", refs=[{"sketch": "low", "at": [7, 7]}])
    lid = {"refs": [{"sketch": "high", "at": [7, 7]}], "refs2": [{"sketch": "rail", "at": [0, 14]}]}
    step = d("sf_surface", id="lid", kind="patch", **lid)
    meta = bodies.load_meta(step, surface.META)
    _print(meta.pop(surface.CLOSER, None) is True, "a new patch is marked")
    bodies.save_meta(step, surface.META, meta)  # (as a design from before has it)
    step.touch()
    d.doc.recompute()
    d("sf_surface", id="solid", kind="stitch", refs=[{"step": n} for n in ("walls", "floor", "lid")])
    d("fillet", id="round", radius=2, edges={"type": "line", "parallel": [0, 0, 1], "count": 4})
    d("shell", id="hollow", thickness=1, faces={"normal": [0, 0, -1], "count": 1})

    def state(doc, what):
        """(the lid, how far it is beside the rail, the shell's shape)"""
        bad = [o.Label for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
        _print(not bad, "saved beside its rail, %s: no step in error %s" % (what, bad))
        step, last = doc.getObject("lid"), doc.getObject("hollow").Shape
        rail = step.Refs2[0][0].Shape.Edges[0].discretize(81)
        return step, farthest(step.Shape, rail), last

    def same(last, what):
        ok = last.isValid() and len(last.Solids) == 1 and len(last.Faces) == faces
        _print(ok, "saved beside its rail, %s: a sound shell, %d faces" % (what, len(last.Faces)))
        # (a file rounds a corner's place to 1e-15 mm, and OpenCASCADE's filling makes 1e-7 of that)
        near(last.Volume, volume, 5e-4, "saved beside its rail, %s: its volume" % what)

    step, off, last = state(d.doc, "as it was")
    _print(off > 0.1, "saved beside its rail: %.3f mm off as it was" % off)
    volume, faces, lid_was = last.Volume, len(last.Faces), step.Shape.Area
    path = os.path.join(tempfile.mkdtemp(), "rail.FCStd")
    d.doc.saveAs(path)
    d.close()
    doc = App.openDocument(path)
    same(state(doc, "opened")[2], "opened")
    doc.getObject("lid").touch()
    doc.recompute()
    step, _off, last = state(doc, "computed again")
    near(step.Shape.Area, lid_was, 1e-5, "saved beside its rail, computed again: the same lid")
    same(last, "computed again")
    note = getattr(step, surface.WARNING, "")
    _print("0.3" in note and "press OK" in note, "and it says so: %s" % note)
    conf.create(doc)
    (thin,) = conf.add_rows(doc)
    size = conf.aspect_for(doc, "model", doc.getObject("hollow"), "Value")
    (column,) = conf.add_columns(doc, [size])
    conf.set_cell(doc, thin, column, "0.5 mm")
    first = conf.load(doc)["active"]
    for row, wall in ((thin, 0.5), (first, 1.0)):
        conf.activate(doc, row)
        step.touch()
        doc.recompute()
        near(doc.getObject("hollow").Value.Value, wall, 1e-9, "saved beside its rail, a configuration's row: its wall")
        near(step.Shape.Area, lid_was, 1e-5, "in it the same lid")
        _print(surface.from_before(step), "and no other mark on it")
    same(doc.getObject("hollow").Shape, "back in the first row")
    kind, refs, options = surface.read(step)  # (what its dialog does)
    step = surface.build(kind, refs, options, step)
    step.recompute()
    off = farthest(step.Shape, step.Refs2[0][0].Shape.Edges[0].discretize(81))
    _print(off < 0.01, "saved beside its rail, edited: %.4f mm off" % off)
    _print(not getattr(step, surface.WARNING, ""), "edited: nothing left to say")
    doc.recompute()
    hollow = doc.getObject("hollow")
    kind, why = timeline_ops.problem(hollow)
    _print(kind == "error" and not hollow.Shape.isValid(), "edited: the 1 mm shell does not stand it and says so: %s" % why)
    area = step.Shape.Area
    other = App.newDocument("RailCopy")
    other.copyObject([bodies.body_of(step)], True)
    copies = [o.Name for o in other.Objects if surface.kind_of(o) == "patch" and o.Refs2]
    _print(len(copies) == 1, "the lid copied into another design %s" % copies)
    path = os.path.join(tempfile.mkdtemp(), "copy.FCStd")
    other.saveAs(path)
    App.closeDocument(other.Name)
    other = App.openDocument(path)
    for copied in map(other.getObject, copies):
        copied.touch()
        other.recompute()
        near(copied.Shape.Area, area, 1e-5, "edited, copied into another design, saved, opened, computed: the same")
        _print(not surface.from_before(copied), "and it is still marked")
    App.closeDocument(other.Name)
    App.closeDocument(doc.Name)


# -- Extrude: a taper from a slanted or curved start ------------------------------------------------
def on_plane(point, normal):
    return ("plane", V(*point), V(*normal))


def _angles(shape, n=V(0, 0, 1)):
    """The angles (degrees) of the shape's faces to the direction n, at 5 x 5 places on each."""
    found = []
    for face in shape.Faces:
        u0, u1, v0, v1 = face.ParameterRange
        for i in range(5):
            for j in range(5):
                u, v = u0 + (u1 - u0) * (0.1 + 0.2 * i), v0 + (v1 - v0) * (0.1 + 0.2 * j)
                if face.isPartOfDomain(u, v):
                    found.append(math.degrees(math.asin(min(1.0, abs(face.normalAt(u, v).dot(n))))))
    return found


def _tapered(edges, start, **options):
    from fission180 import surface_core as core
    from fission180 import surface_geom as geom

    o = dict({"start": "object", "distance": 10.0, "taper": 20.0}, **options)
    return geom.extrude_curves(edges, V(0, 0, 1), core.with_defaults("extrude", o), start=start)


def taper_from_slanted_start():
    t = math.tan(math.radians(20))
    line = Part.LineSegment(V(0, 0, 0), V(20, 0, 0)).toShape()
    # a line along x, a start sloping across it (z = 5 + y / 2): the start stays level along the
    # line, at z 5; the wall leans to the left (+y) and ends on z = 15 + y / 2:
    got = _tapered([line], on_plane((0, 0, 5), (0, -0.5, 1)))
    rise = 10.0 / (1 - t / 2)  # z - 5 = 10 + y / 2 with y = (z - 5) t
    near(got.Area, 20 * rise / math.cos(math.radians(20)), 1e-9, "taper, start sloping across a line")
    _print(abs(got.BoundBox.YMax - rise * t) < 1e-6 and len(got.Faces) == 1, "taper: it leans to the left")
    # a start sloping along the line, z = 5 + x / 2: the wall holds the slanted line
    # and stands at 20 degrees to z; its ends run along the wall's steepest lines
    got = _tapered([line], on_plane((0, 0, 5), (-0.5, 0, 1)))
    angles = _angles(got)
    _print(max(abs(a - 20) for a in angles) < 1e-6, "taper, start sloping along a line: 20 degrees")
    points = [v.Point for v in got.Vertexes]
    ends = sorted(abs(p.z - 5 - p.x / 2) for p in points)
    _print(max(abs(e) for e in ends[:2]) < 1e-9 and max(abs(e - 10) for e in ends[2:]) < 1e-9,
           "taper: from the start plane to 10 above it (%s)" % ends)
    # a square on a sloping start: four flat walls that meet in four corner edges
    square = Part.makePolygon([V(10, 10, 0), V(-10, 10, 0), V(-10, -10, 0), V(10, -10, 0), V(10, 10, 0)])
    for taper, what in ((15.0, "out"), (-15.0, "in")):
        got = _tapered(square.Edges, on_plane((0, 0, 5), (-0.3, 0, 1)), taper=taper)
        angles = _angles(got)
        _print(got.isValid() and len(got.Faces) == 4, "taper %s: four walls" % what)
        _print(max(abs(a - 15) for a in angles) < 1e-6, "taper %s: 15 degrees all round" % what)
        rims = Part.sortEdges([e for e in got.Edges if len(got.ancestorsOfType(e, Part.Face)) == 1])
        _print(len(rims) == 2 and all(Part.Wire(r).isClosed() for r in rims),
               "taper %s: two closed rims" % what)
        solid = _capped(got, rims)
        near(solid.Volume, _leaning_prism(15.0 if taper > 0 else -15.0), 1e-6, "taper %s: the volume" % what)
        solid = None
    # both ways, a taper each
    got = _tapered([line], on_plane((0, 0, 5), (0, -0.5, 1)), direction="two_sides", distance2=4.0,
                   taper2=10.0)
    _print(len(got.Faces) == 2 and got.isValid(), "taper, Two Sides: two walls")
    angles = sorted(_angles(got))
    _print(abs(angles[0] - 10) < 1e-6 and abs(angles[-1] - 20) < 1e-6, "taper, Two Sides: 10 and 20")


def _capped(shell, rims):
    faces = list(shell.Faces) + [Part.Face(Part.Wire(r)) for r in rims]
    made = Part.makeCompound(faces)
    made.sewShape(1e-6)
    solid = Part.makeSolid(made.Shells[0])
    if solid.Volume < 0:
        solid.reverse()
    return solid


def _leaning_prism(taper):
    """The 20 x 20 square's walls from z = 5 + 0.3 x to 10 above it, summed over x and y: every
    wall is a plane through its slanted (or level) start line at `taper` to z."""
    s = math.sin(math.radians(taper))
    planes = []  # (point, outward normal)
    level = [(V(10, 0, 8), V(1, 0, 0), V(0, 1, 0)), (V(-10, 0, 2), V(-1, 0, 0), V(0, 1, 0))]
    slope = V(1, 0, 0.3)
    slope.normalize()
    level += [(V(0, 10, 5), V(0, 1, 0), slope), (V(0, -10, 5), V(0, -1, 0), slope)]
    for point, out, along in level:
        up = V(0, 0, 1) - along * along.z
        m = out * math.sqrt(1 - (s / up.Length) ** 2) - up * (s / up.Length**2)
        planes.append((point, m))
    # the body between the four planes, over z = 5 + 0.3 x and under 10 above it: a box cut
    box = Part.makeBox(80, 80, 80, V(-40, -40, -30))
    for point, m in planes + [(V(0, 0, 5), V(0.3, 0, -1)), (V(0, 0, 15), V(-0.3, 0, 1))]:
        beyond = Part.makeBox(600, 600, 300, V(-300, -300, 0))
        beyond.Placement = App.Placement(point, App.Rotation(V(0, 0, 1), m))
        box = box.cut(beyond)
    return box.Volume


def taper_from_curved_start():
    # a line along the axis of a cylinder of radius 30 lying on y: the start is level, at z 30
    # above the axis; the wall leans 20 degrees and ends on the cylinder moved up by 10
    tube = Part.makeCylinder(30, 80, V(0, -40, -30), V(0, 1, 0))
    side = [f for f in tube.Faces if f.Surface.TypeId == "Part::GeomCylinder"][0]
    line = Part.LineSegment(V(0, -10, 5), V(0, 10, 5)).toShape()
    got = _tapered([line], ("shape", side))
    a = math.radians(20)
    # the ray from (0, 0) (z over the start) at the angle a meets the circle of radius 30 about (0, -20)
    far = -20 * math.cos(a) + math.sqrt((20 * math.cos(a)) ** 2 + 500)
    near(got.Area, 20 * far, 1e-6, "taper, a line along a cylinder")
    # a line across it: every place of the wall leans 20 degrees
    line = Part.LineSegment(V(-10, 0, 5), V(10, 0, 5)).toShape()
    got = _tapered([line], ("shape", side))
    angles = _angles(got)
    _print(max(abs(x - 20) for x in angles) < 0.02, "taper, a line across a cylinder: 20 degrees (%.4f .. %.4f)" % (min(angles), max(angles)))
    # a circle on it, out and in: one smooth wall
    circle = Part.makeCircle(8, V(0, 0, 5))
    for taper in (12.0, -12.0):
        got = _tapered([circle], ("shape", side), taper=taper)
        angles = _angles(got)
        _print(got.isValid() and max(abs(x - 12) for x in angles) < 0.05,
               "taper %g, a circle on a cylinder: 12 degrees (%.4f .. %.4f)" % (taper, min(angles), max(angles)))
        rims = Part.sortEdges([e for e in got.Edges if len(got.ancestorsOfType(e, Part.Face)) == 1 and not e.isSeam(got.Faces[0])])
        _print(len(rims) == 2, "taper %g, a circle: two rims" % taper)
    # a rectangle on it: walls that meet at corners, two flat and two bent
    box = Part.makePolygon([V(8, 6, 5), V(-8, 6, 5), V(-8, -6, 5), V(8, -6, 5), V(8, 6, 5)])
    for taper in (10.0, -10.0):
        got = _tapered(box.Edges, ("shape", side), taper=taper)
        loose = [e for e in got.Edges if len(got.ancestorsOfType(e, Part.Face)) == 1]
        rims = Part.sortEdges(loose)
        _print(got.isValid() and len(rims) == 2 and all(Part.Wire(r).isClosed() for r in rims),
               "taper %g, a rectangle on a cylinder: two closed rims (%d)" % (taper, len(rims)))
        angles = _angles(got)
        _print(max(abs(x - 10) for x in angles) < 0.05, "taper %g, a rectangle: 10 degrees (%.4f .. %.4f)" % (taper, min(angles), max(angles)))


def taper_refused():
    for what, taper, distance in (("in too far", -60.0, 30.0), ("too steep", 80.0, 5.0)):
        square = Part.makePolygon([V(10, 10, 0), V(-10, 10, 0), V(-10, -10, 0), V(10, -10, 0), V(10, 10, 0)])
        why = ""
        try:
            _tapered(square.Edges, on_plane((0, 0, 5), (-0.5, 0, 1)), taper=taper, distance=distance)
        except Exception as exc:
            why = str(exc)
        _print("smaller angle" in why, "taper %s: refused (%s)" % (what, why[:70]))


# -- Extrude, All: the bodies follow the timeline ---------------------------------------------------
def all_follows():
    from fission180 import bodies, surface, timeline_ops

    d = Design("All")
    d("sf_curves", id="s", plane="XY", curves=[{"line": [0, 0, 30, 0]}])
    d("sf_primitive", id="box1", kind="box", center=[0, 0], length=20, width=20, height=20, operation="new_body")
    step = d("sf_surface", id="w", kind="extrude", refs=[{"sketch": "s", "at": [15, 0]}], options={"extent": "all"})
    near(step.Shape.Area, 30 * 20, 1e-9, "All: up to the box, 20 high (no bodies given: the visible ones)")
    # a body made after it in the timeline does not count (Fusion works from left to right)
    d("sf_primitive", id="box2", kind="box", center=[60, 0], length=10, width=10, height=50, operation="new_body")
    d.doc.recompute()
    near(step.Shape.Area, 30 * 20, 1e-9, "All: a body after it in the timeline does not count")
    # dragged before it, it does
    order = timeline_ops.step_order(d.doc)
    body2 = bodies.body_of(d.builder.objects["box2"])
    _print(order.index(body2.Tip.Name) > order.index(step.Name), "All: the second box stands after it")
    timeline_ops.move(d.doc, step.Name, len(order))
    d.doc.recompute()
    near(step.Shape.Area, 30 * 50, 1e-9, "All: with the body before it in the timeline: 50 high")
    # a body put in before it, with the history marker rolled back
    d("roll", before="w")
    d("sf_primitive", id="box3", kind="box", center=[90, 0], length=5, width=5, height=70, operation="new_body")
    d("roll", end=True)
    timeline_ops.recompute(d.doc)
    near(step.Shape.Area, 30 * 70, 1e-9, "All: a body put in before it, rolled back: 70 high")
    path = os.path.join(tempfile.mkdtemp(), "all.FCStd")
    d.doc.saveAs(path)
    d.close()
    doc = App.openDocument(path)
    step = [o for o in doc.Objects if surface.kind_of(o) == "extrude"][0]
    step.touch()
    doc.recompute()
    near(step.Shape.Area, 30 * 70, 1e-9, "All: the same after save and open")
    App.closeDocument(doc.Name)


def new_body_beside_a_surface():
    """A New Body made while a surface body is the one worked in leaves the surface alone (it
    became the surface body's next step: 0 surfaces left)."""
    from fission180 import bodies, surface

    circle = {"circle": [50, 0, 5]}

    def box(d):
        d("sf_primitive", id="b", kind="box", center=[60, 0], length=10, width=10, height=5, operation="new_body")
        return 500.0

    def sketches(d):
        d("sf_curves", id="p", plane="XY", curves=[circle])
        d("sf_curves", id="q", plane="XY", offset=20, curves=[circle])
        d("sf_curves", id="c", plane="XZ", curves=[{"line": [50, 0, 50, 20]}])

    def extrude(d):
        sketches(d)
        d("extrude", id="e", profile="p", distance=20, operation="new_body")
        return math.pi * 500

    def loft(d):
        sketches(d)
        d("sf_loft", id="e", profiles=[{"profile": "p"}, {"profile": "q"}])
        return math.pi * 500

    def sweep(d):
        sketches(d)
        d("sf_sweep", id="e", profile="p", path="c")
        return math.pi * 500

    for case in (box, extrude, loft, sweep):
        d = Design("Beside")
        d("sf_curves", id="s", plane="XY", curves=[{"line": [0, 0, 30, 0]}])
        step = d("sf_surface", id="w", kind="extrude", refs=[{"sketch": "s", "at": [15, 0]}], options={"distance": 10})
        want = case(d)
        d.doc.recompute()
        surfaces = surface.surface_bodies(d.doc)
        solids = bodies.solid_bodies(d.doc)
        _print(len(surfaces) == 1 and abs(surfaces[0].Shape.Area - 300) < 1e-6,
               "%s beside a surface body: the surface is still there" % case.__name__)
        _print(len(solids) == 1 and abs(solids[0].Shape.Volume - want) < 1e-3 * want,
               "%s beside a surface body: a body of its own" % case.__name__)
        _print(bodies.body_of(step) not in solids, "%s: not in the surface's body" % case.__name__)
        d.close()


def lofts_in_a_moved_body():
    from fission180 import loft

    # the body (and the sketches in it) turned and moved: the loft goes with it
    d = Design("Moved")
    rails = barrel(d, 4)
    step = d("sf_loft", id="l", profiles=[{"profile": "a"}, {"profile": "b"}], rails=rails)
    body = loft.owner_body(step)
    body.Placement = App.Placement(V(100, -50, 7), App.Rotation(V(1, 1, 0), 40))
    step.touch()
    d.doc.recompute()
    want = simpson(lambda z: math.pi * bulge(z) ** 2, 0, 40)
    near(step.Shape.Volume, want, 1e-5, "moved body: 4 rails, the same barrel")
    points = [body.Placement.multVec(p) for p in bulge_points(4)]
    off = farthest(body.Shape, points)
    _print(off < 1e-3, "moved body: the rails moved with it lie on it (%.6f mm off)" % off)
    d.close()
    d = Design("MovedStart")
    step = d("sf_loft", id="l", profiles=squares(d), start_points=[[10, 10], [-10, 10]])
    loft.owner_body(step).Placement = App.Placement(V(5, 6, 7), App.Rotation(V(0, 1, 1), 70))
    step.touch()
    d.doc.recompute()
    near(step.Shape.Volume, TWISTED, 1e-6, "moved body: the start points hold")
    d.close()


def lofts_that_cut():
    # the barrel cut out of a block 40 x 40 x 40
    d = Design("CutBarrel")
    d("sf_curves", id="bs", plane="XY",
      curves=[{"polyline": [[20, 20], [-20, 20], [-20, -20], [20, -20], [20, 20]]}])
    d("extrude", id="box", profile="bs", distance=40)
    rails = barrel(d, 4)
    step = d("sf_loft", id="l", profiles=[{"profile": "a"}, {"profile": "b"}], rails=rails, operation="cut")
    want = 64000 - simpson(lambda z: math.pi * bulge(z) ** 2, 0, 40)
    near(step.Shape.Volume, want, 1e-5, "Cut with 4 rails: the block less the barrel")
    _print(step.Shape.isValid() and len(step.Shape.Solids) == 1, "Cut with 4 rails: valid")
    d.close()


def the_ai_uses_them():
    """The AI's own tools (headless host): start points, four rails, a patch with a weight."""
    from fission180.ai import headless

    host = headless.HeadlessHost()

    def call(tool, **args):
        answer = headless.call(tool, args, host)
        return answer["text"], bool(answer["is_error"])

    def sketch(offset):
        text, error = call(
            "create_sketch", plane="XY", offset=offset, geometry=[{"rect": [-10, -10, 10, 10]}]
        )
        found = re.search(r"id is '([^']+)'", text)
        if error or not found:
            raise RuntimeError(text)
        call("rename", target=found.group(1), name="Square at %d" % offset)
        return {"profile": found.group(1)}

    call("new_design", name="AiLoft")
    profiles = [sketch(0), sketch(40)]
    text, error = call("loft", profiles=profiles, start_points=[[10, 10], [-10, 10]])
    _print(not error, "AI: a loft with start points (%s)" % text[:90].replace("\n", " "))
    solids = [o for o in App.ActiveDocument.Objects if getattr(o, "Fission180Type", "") == "Loft"]
    near(solids[0].Shape.Volume if solids else 0, TWISTED, 1e-6, "AI: the quarter twist")
    for _k in range(3):  # (it asks for names first)
        text, error = call("loft", profiles=profiles, start_points=[[10, 10], None, None])
        asked = re.search(r"Call rename for .*?id ([\w ]+?)\)", text)
        if not asked:
            break
        call("rename", target=asked.group(1), name="Twisted block %d" % _k)
    _print(error and "start_points" in text, "AI: three start points for two profiles: %s" % text[:120])


CASES = (
    the_ai_uses_them,
    lofts_in_a_moved_body,
    lofts_that_cut,
    new_body_beside_a_surface,
    taper_from_slanted_start,
    taper_from_curved_start,
    taper_refused,
    all_follows,
    patch_weight,
    patch_weight_per_edge,
    patch_weight_keeps_the_bend,
    patch_weight_with_interior,
    patch_curvature_is_reached_or_refused,
    patch_weight_refused,
    patch_goes_through_its_rail,
    patch_rail_of_another_loop,
    patch_saved_beside_its_rail,
    three_rails,
    rails_to_a_point,
    one_and_two_rails_that_turn,
    straight_profiles_and_rails,
    rails_that_end_along_the_profile,
    rails_edit_and_reopen,
    rails_refused,
    closed_with_guides,
    closed_is_smooth,
    start_points,
    start_follows_the_sketch,
    surface_lofts,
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
            _print(False, "%s raised %s" % (case.__name__, exc))
    print("loft surface parity done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
