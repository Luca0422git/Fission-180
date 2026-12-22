# SPDX-License-Identifier: LGPL-2.1-or-later
"""The loft and surface options of the parity round of 2026-12-22, in real FreeCAD without a
window (Fission180Tests/unit/test_loft_surface_parity_freecad.py runs it). Every size is worked
out by hand or summed finely from the formula of the shape, never read from the code.

Prints "loft surface parity OK|BAD <what>" and "loft surface parity done <n>".
"""

import math
import os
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
    d.close()


CASES = (
    three_rails,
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
