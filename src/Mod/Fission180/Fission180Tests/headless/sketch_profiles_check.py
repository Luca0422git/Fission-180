# SPDX-License-Identifier: LGPL-2.1-or-later
"""The closed areas of a sketch, for shapes a person draws (sketch_regions.py finds and
shades them, sketch_area_fill.py mends FreeCAD's "InternalFaceN", which Extrude takes).
Real FreeCAD, no window; run by Fission180Tests/unit/test_sketch_profiles_freecad.py. Prints
"profiles check BAD <what>" for every failed check and "profiles check done <n>" at the end.

Every case says which areas there must be, worked out by hand. For each: the shading shows
them, Extrude offers the same ones, no two overlap, and each one extruded 5 mm is one valid
solid of area x 5.
"""

import math

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock

V = App.Vector
Z = V(0, 0, 1)
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("profiles check %s %s" % ("ok" if ok else "BAD", what), flush=True)


# -- drawing --------------------------------------------------------------------------------------
def line(x0, y0, x1, y1):
    return Part.LineSegment(V(x0, y0, 0), V(x1, y1, 0))


def poly(*points, close=True):
    ends = list(points) + ([points[0]] if close else [])
    return [line(*a, *b) for a, b in zip(ends, ends[1:])]


def rect(x0, y0, x1, y1):
    return poly((x0, y0), (x1, y0), (x1, y1), (x0, y1))


def circle(x, y, r):
    return Part.Circle(V(x, y, 0), Z, r)


def arc(x, y, r, a0, a1):
    return Part.ArcOfCircle(circle(x, y, r), math.radians(a0), math.radians(a1))


def ellipse(x, y, a, b):
    return Part.Ellipse(V(x + a, y, 0), V(x, y + b, 0), V(x, y, 0))


def spline(*points, closed=False):
    curve = Part.BSplineCurve()
    curve.interpolate([V(x, y, 0) for x, y in points], PeriodicFlag=closed)
    return curve


def eight():
    """A closed spline that crosses itself once, in the origin, and the area of one lobe."""
    points = []
    for i in range(24):
        t = 2 * math.pi * i / 24
        points.append((20 * math.sin(t), 10 * math.sin(2 * t)))
    curve = spline(*points, closed=True)
    line_points = curve.toShape().discretize(20001)
    twice = 0.0
    for a, b in zip(line_points, line_points[1:]):
        if a.x >= 0 and b.x >= 0:
            twice += a.x * b.y - b.x * a.y
    return curve, abs(twice) / 2


def lens(r, d):
    return 2 * r * r * math.acos(d / (2 * r)) - d / 2.0 * math.sqrt(4 * r * r - d * d)


# -- the cases ------------------------------------------------------------------------------------
def cases():
    pi = math.pi
    found = {}
    # gaps a hair wide: what looks closed is closed
    for gap in (1e-6, 1e-5, 1e-3, 5e-3):
        found["rectangle with a gap of %g mm" % gap] = (
            poly((0, 0), (40, 0), (40, 20), (0, 20), (0, gap), close=False), [800.0])
    found["rectangle, a side stops 0.004 mm short of the middle of another"] = (
        poly((0, 0), (40, 0), (40, 20), (0, 20), close=True) + [line(20, 0, 20, 19.996)],
        [400.0, 400.0])
    found["arc 0.004 mm short of a full circle"] = (
        [arc(0, 0, 10, 0, 360 - math.degrees(0.0004))], [100 * pi])
    found["gaps at all four corners"] = (
        [line(0.003, 0, 40, 0), line(40, 0.003, 40, 20), line(39.997, 20, 0, 20),
         line(0, 19.997, 0, 0)], [800.0])
    found["half circle whose line misses both ends by 0.003 mm"] = (
        [arc(0, 0, 10, 0, 180), line(-9.997, 0, 9.997, 0)], [50 * pi])
    found["corners drawn 0.003 mm too long, one of them slanting"] = (
        [line(-0.003, 0, 40.003, 0), line(40, -0.003, 30, 20.003), line(30.003, 20, 0, 20),
         line(0, 20.003, 0, -0.003)], [700.0])
    found["a slanting line 0.003 mm too long across a rectangle"] = (
        rect(0, 0, 40, 20) + [line(10, -0.003, 30, 20.003)], [400.0, 400.0])
    found["a slot 0.07 mm wide with a gap of 0.003 mm"] = (
        [line(0, 0, 40, 0), line(40, 0, 40, 0.07), line(40, 0.07, 0, 0.07),
         line(0, 0.07, 0, 0.003)], [2.8])
    # ... and what is open stays open
    found["rectangle with a gap of 0.5 mm"] = (
        poly((0, 0), (40, 0), (40, 20), (0, 20), (0, 0.5), close=False), [])
    found["a tiny U, 0.05 mm wide"] = (
        [line(0, 0, 0, 0.05), line(0, 0, 0.05, 0), line(0.05, 0, 0.05, 0.05)], [])
    found["two lines beside each other, 0.01 mm apart"] = (
        [line(0, 0, 40, 0), line(0, 0.01, 40, 0.01)], [])
    found["a lone line"] = ([line(0, 0, 10, 5)], [])
    found["a zigzag"] = (poly((0, 0), (10, 5), (20, 0), (30, 5), close=False), [])
    # overlapping, touching, crossing
    found["two circles overlapping"] = (
        [circle(0, 0, 10), circle(12, 0, 10)],
        [lens(10, 12), 100 * pi - lens(10, 12), 100 * pi - lens(10, 12)])
    found["a circle touching another from inside"] = (
        [circle(0, 0, 5), circle(2, 0, 3)], [9 * pi, 16 * pi])
    found["two circles touching from outside"] = (
        [circle(0, 0, 5), circle(8, 0, 3)], [9 * pi, 25 * pi])
    found["three circles touching in one point"] = (
        [circle(0, 0, 5), circle(2, 0, 3), circle(4, 0, 1)], [pi, 8 * pi, 16 * pi])
    found["circle touching the four sides of a square"] = (
        rect(-10, -10, 10, 10) + [circle(0, 0, 10)], [100 * pi] + [(400 - 100 * pi) / 4] * 4)
    found["bow tie"] = (poly((0, 0), (20, 10), (20, 0), (0, 10)), [50.0, 50.0])
    star = [(10 * math.cos(pi / 2 + 4 * pi * i / 5), 10 * math.sin(pi / 2 + 4 * pi * i / 5))
            for i in range(5)]
    inner = 10 * math.cos(2 * pi / 5) / math.cos(pi / 5)
    pentagon = 2.5 * inner * inner * math.sin(2 * pi / 5)
    side = 2 * inner * math.sin(pi / 5)
    tip = 0.5 * side * (10 - inner * math.cos(pi / 5))
    found["five-pointed star drawn in one go"] = (poly(*star), [pentagon] + [tip] * 5)
    curve, lobe = eight()
    found["a spline figure of eight"] = ([curve], [lobe, lobe])
    looped = [(0, 0), (10, 1), (20, 0), (30, 1), (40, 0), (46, 3), (44, 6), (41, 3), (46, 0),
              (60, 1), (70, 0), (80, 1), (90, 0)]
    found["a long spline with one small loop"] = ([spline(*looped)], None)
    found["lines crossing past the corners"] = (
        [line(-2, 0, 42, 0), line(40, -2, 40, 22), line(42, 20, -2, 20), line(0, 22, 0, -2)],
        [800.0])
    found["two squares touching in one corner"] = (
        rect(0, 0, 10, 10) + rect(10, 10, 20, 20), [100.0, 100.0])
    found["two rectangles sharing part of a side"] = (
        rect(0, 0, 20, 10) + rect(5, 10, 15, 30), [200.0, 200.0])
    found["a rectangle drawn twice in the same place"] = (
        rect(0, 0, 20, 10) + rect(0, 0, 20, 10), [200.0])
    found["a circle drawn twice in the same place"] = (
        [circle(0, 0, 5), circle(0, 0, 5)], [25 * pi])
    found["a line through a circle's centre"] = (
        [circle(0, 0, 10), line(-15, 0, 15, 0)], [50 * pi, 50 * pi])
    found["six lines from one point to a circle"] = (
        [circle(0, 0, 10)] + [line(0, 0, 10 * math.cos(pi * i / 3), 10 * math.sin(pi * i / 3))
                              for i in range(6)], [100 * pi / 6] * 6)
    found["a grid of 10 by 10"] = (
        [line(0, 5 * i, 50, 5 * i) for i in range(11)]
        + [line(5 * i, 0, 5 * i, 50) for i in range(11)], [25.0] * 100)
    # islands
    found["islands in islands"] = (
        rect(-20, -20, 20, 20) + [circle(0, 0, 15)] + rect(-8, -8, 8, 8) + [circle(0, 0, 4)],
        [1600 - 225 * pi, 225 * pi - 256, 256 - 16 * pi, 16 * pi])
    found["an island touching the outline"] = (
        rect(0, 0, 40, 20) + rect(0, 5, 10, 15), [100.0, 700.0])
    found["an island touching the outline in a corner"] = (
        rect(0, 0, 40, 20) + poly((0, 10), (5, 5), (5, 15)), [25.0, 775.0])
    # lines that close nothing
    found["a line that ends inside the area"] = (
        rect(0, 0, 40, 20) + [line(20, 0, 20, 10)], [800.0])
    found["a line lying inside the area"] = (
        rect(0, 0, 40, 20) + [line(10, 10, 30, 10)], [800.0])
    found["a cross inside a circle"] = (
        [circle(0, 0, 10), line(-3, 0, 3, 0), line(0, -3, 0, 3)], [100 * pi])
    found["a line touching a circle"] = (
        [circle(0, 0, 10), line(-20, 10, 20, 10)], [100 * pi])
    found["a line from a corner outwards"] = (
        rect(0, 0, 40, 20) + [line(40, 20, 60, 40)], [800.0])
    # an old drawing: corners that miss by a hair, two sides that meet in one drawn twice
    # (their ends touch their own copies: no gap was seen there, the outline stayed open)
    twice = [line(40.0004, 20, 0, 20), line(0, 19.9996, 0, 0)]
    found["a rectangle with hair gaps and two sides drawn twice"] = (
        [line(0, 0, 40, 0), line(40, 0, 40, 20)] + twice + twice, [800.0])
    # other curves
    found["an ellipse"] = ([ellipse(0, 0, 10, 5)], [50 * pi])
    found["an ellipse cut by a line"] = (
        [ellipse(0, 0, 10, 5), line(0, -9, 0, 9)], [25 * pi, 25 * pi])
    found["a slot"] = (
        [arc(0, 0, 5, 90, 270), arc(20, 0, 5, 270, 450), line(0, -5, 20, -5), line(20, 5, 0, 5)],
        [200 + 25 * pi])
    # sizes and places
    found["a square of 0.02 mm"] = (rect(0, 0, 0.02, 0.02), [0.0004])
    found["a circle of 0.05 mm in a plate of 2 m"] = (
        rect(0, 0, 2000, 1000) + [circle(1000, 500, 0.05)],
        [pi * 0.0025, 2e6 - pi * 0.0025])
    found["a rectangle of 100 m"] = (rect(0, 0, 1e5, 5e4), [5e9])
    found["two overlapping circles 10 m from the origin"] = (
        [circle(10000, 10000, 10), circle(10012, 10000, 10)],
        [lens(10, 12), 100 * pi - lens(10, 12), 100 * pi - lens(10, 12)])
    return found


def _areas_match(got, want, tol=2e-4):
    got, want = sorted(got), sorted(want)
    return len(got) == len(want) and all(
        abs(g - w) <= tol * max(w, 1e-9) for g, w in zip(got, want))


def _short(values):
    text = ", ".join("%.6g" % v for v in sorted(values)[:8])
    return "[%s%s]" % (text, ", ..." if len(values) > 8 else "")


def _new(name, geometry):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    plane = [o for o in body.Origin.OutList if getattr(o, "Role", "") == "XY_Plane"][0]
    sketch.AttachmentSupport = (plane, [""])
    sketch.MapMode = "FlatFace"
    sketch.addGeometry(geometry, False)
    doc.recompute()
    return doc, body, sketch


def check(label, geometry, want):
    from fission180 import extrude, sketch_regions

    if want is None:  # one loop of a spline: its area from the curve itself
        points = geometry[0].toShape().discretize(4001)
        i, j = sketch_regions.self_crossings([(p.x, p.y) for p in points])[0]
        loop = points[i + 1 : j + 1]
        want = [abs(sum(a.x * b.y - b.x * a.y
                        for a, b in zip(loop, loop[1:] + loop[:1]))) / 2]

    doc, _body, sketch = _new("profiles", geometry)
    try:
        shaded = [f.Area for f in sketch_regions.profile_regions(sketch)]
        _print(_areas_match(shaded, want),
               "%s: shaded %s, expected %s" % (label, _short(shaded), _short(want)))
        offered = extrude.profile_regions(sketch)
        areas = [f.Area for _n, f in offered]
        _print(_areas_match(areas, want),
               "%s: Extrude offers %s, expected %s" % (label, _short(areas), _short(want)))
        points = [sketch_regions.inner_point(f) for _n, f in offered]
        twice = [n for i, (n, _f) in enumerate(offered) if points[i] is None or sum(
            1 for _m, g in offered if g.isInside(points[i], 1e-7, True)) != 1]
        _print(not twice, "%s: no area lies over another (%s)" % (label, twice))
        bad = []
        for name, face in offered[:12]:
            step = extrude.build([(sketch, name)], {"distance": 5.0, "operation": "new_body"},
                                 hide=False)
            doc.recompute()
            shape = step.Shape
            volume = 0.0 if shape.isNull() else shape.Volume
            if (abs(volume - 5 * face.Area) > 1e-3 * max(5 * face.Area, 1e-9)
                    or len(shape.Solids) != 1 or not shape.isValid()):
                bad.append((name, volume, 5 * face.Area, list(step.State)))
        _print(not bad, "%s: each area extrudes as one solid (%s)" % (label, bad))
    finally:
        App.closeDocument(doc.Name)


def whole_sketches():
    """The whole sketch as the profile (the AI tools' way) when a line in it is open: a hair
    gap, and an outline with a line across or beside it (before: "no closed area" and "Wire
    is not closed"). Extrude 5 mm and Revolve about the sketch's X axis, both built from the
    areas the whole sketch covers (a hole stays out)."""
    from fission180 import extrude, revolve

    gap = poly((0, 10), (40, 10), (40, 30), (0, 30), (0, 10.003), close=False)
    hole = [circle(20, 20, 5)]
    made = {
        "a rectangle with a gap of 0.003 mm": (gap, 800.0),
        "... with a hole in it": (gap + hole, 800.0 - 25 * math.pi),
        "a rectangle and a line beside it": (rect(0, 10, 40, 30) + [line(50, 0, 50, 9)], 800.0),
        "a rectangle with a hole and a line across it": (
            rect(0, 10, 40, 30) + hole + [line(10, 0, 10, 40)], 800.0 - 25 * math.pi),
    }
    for label, (geometry, area) in made.items():
        for kind, want in (("extrude", 5 * area), ("revolve", 2 * math.pi * 20 * area)):
            doc, body, sketch = _new("whole", geometry)
            try:
                if kind == "extrude":
                    step = extrude.build([(sketch, "")],
                                         {"distance": 5.0, "operation": "new_body"})
                else:
                    axis = [o for o in body.Origin.OutList if getattr(o, "Role", "") == "X_Axis"]
                    step = revolve.build([(sketch, "")], (axis[0], ""), {"operation": "new_body"})
                doc.recompute()
                volume = 0.0 if step.Shape.isNull() else step.Shape.Volume
                _print(abs(volume - want) < 1e-3 * want and "Invalid" not in step.State,
                       "whole sketch, %s, %s: %.3f, expected %.3f" % (label, kind, volume, want))
            except Exception as exc:
                _print(False, "whole sketch, %s, %s: %s" % (label, kind, exc))
            finally:
                App.closeDocument(doc.Name)


def sweep_and_loft():
    """A Sweep and a Loft of a sketch with an open line in it, the area picked (the dialog)
    or the sketch taken whole (before: FreeCAD's own Pipe / Loft took the whole sketch and
    failed: "A fatal error occurred when making the pipe")."""
    from fission180 import loft, sweep

    outline = rect(10, 0, 14, 5)
    gap = poly((10, 0), (14, 0), (14, 5), (10, 5), (10, 0.002), close=False)
    for label, geometry in (("a line beside it", outline + [line(30, 0, 30, 9)]),
                            ("a gap of 0.002 mm", gap)):  # fmt: skip
        for pick in ("InternalFace1", ""):
            for kind in ("sweep", "loft"):
                doc, body, sketch = _new("swept", geometry)
                other = body.newObject("Sketcher::SketchObject", "Other")
                other.AttachmentSupport = sketch.AttachmentSupport
                try:
                    if kind == "sweep":
                        other.AttachmentSupport = [
                            (o, "") for o in body.Origin.OutList
                            if getattr(o, "Role", "") == "XZ_Plane"]  # fmt: skip
                        other.MapMode = "FlatFace"
                        other.addGeometry(line(12, 0, 12, 20))
                        doc.recompute()
                        step = sweep.build([(sketch, pick)], [(other, "Edge1")], [],
                                           {"operation": "new_body"})
                    else:
                        other.MapMode = "FlatFace"
                        other.AttachmentOffset = App.Placement(V(0, 0, 20), App.Rotation())
                        other.addGeometry(outline)
                        doc.recompute()
                        step = loft.build([(sketch, pick), (other, "")], [], [],
                                          {"operation": "new_body"})
                    doc.recompute()
                    volume = 0.0 if step.Shape.isNull() else step.Shape.Volume
                    _print(abs(volume - 400) < 0.1 and "Invalid" not in step.State,
                           "%s of a sketch with %s (%s): %.3f, expected 400"
                           % (kind, label, pick or "whole", volume))
                except Exception as exc:
                    _print(False, "%s of a sketch with %s (%s): %s"
                           % (kind, label, pick or "whole", exc))
                finally:
                    App.closeDocument(doc.Name)


def curves_added_later():
    """A Sweep and a Loft of a sketch's only area; a line, then a circle drawn in the sketch
    afterwards: it keeps to its area (sketch_profile_keep; more in sketch_profile_keep_check).
    One that lost its note fails, FreeCAD's own Pipe / Loft takes the whole sketch: the timeline
    says what to do, and building it again from its dialog's picks (OK) makes it right for
    good."""
    from fission180 import loft, sweep, timeline_ops

    for kind in ("sweep", "loft"):
        doc, body, sketch = _new("later", rect(10, 0, 14, 5))
        plane = {getattr(o, "Role", ""): o for o in body.Origin.OutList}
        other = body.newObject("Sketcher::SketchObject", "Other")
        other.AttachmentSupport = [(plane["XZ_Plane" if kind == "sweep" else "XY_Plane"], "")]
        other.MapMode = "FlatFace"
        if kind == "loft":
            other.AttachmentOffset = App.Placement(V(0, 0, 20), App.Rotation())
        other.addGeometry(line(12, 0, 12, 20) if kind == "sweep" else rect(10, 0, 14, 5))
        doc.recompute()

        def build(step=None):
            options = {"operation": "new_body"}
            if kind == "sweep":
                return sweep.build([(sketch, "InternalFace1")], [(other, "Edge1")], [], options,
                                   feature=step)
            return loft.build([(sketch, "InternalFace1"), (other, "InternalFace1")], [], [],
                              options, feature=step)

        step = build()
        step.Fission180WholeAreas = ""
        doc.recompute()
        sketch.addGeometry(line(30, 0, 30, 9))
        doc.recompute()
        status, why = timeline_ops.problem(step)
        _print(status == "error" and "press OK" in why and "more curves" in why,
               "%s, a line drawn in its sketch later: says what to do (%s: %s)"
               % (kind, status, why))
        step = build(step)
        doc.recompute()
        sketch.addGeometry(circle(60, 0, 3))
        sketch.addGeometry(line(12, -3, 12, 9))
        doc.recompute()
        volume = 0.0 if step.Shape.isNull() else step.Shape.Volume
        _print(timeline_ops.problem(step)[0] == "" and abs(volume - 400) < 1e-3,
               "%s built again: a circle beside and a line across change nothing (%.3f, %s)"
               % (kind, volume, timeline_ops.problem(step)))
        App.closeDocument(doc.Name)


def whole_on_the_front_plane():
    """The same on the Front plane (the sketch's own plane counts), and a closed outline a
    loose line nearly touches (it was taken twice: "Wires are not coplanar")."""
    from fission180 import extrude

    for label, geometry in (
        ("a gap of 0.003 mm", poly((0, 0), (40, 0), (40, 20), (0, 20), (0, 0.003), close=False)),
        ("a loose line 0.003 mm from the outline", rect(0, 0, 40, 20) + [line(20, 5, 20, 19.997)]),
    ):
        doc, body, sketch = _new("front", [])
        sketch.AttachmentSupport = [
            (o, "") for o in body.Origin.OutList if getattr(o, "Role", "") == "XZ_Plane"]
        sketch.addGeometry(geometry, False)
        doc.recompute()
        try:
            areas = [sub for _o, sub in extrude.expand_whole([(sketch, "")])]
            step = extrude.build([(sketch, "")], {"distance": 5.0, "operation": "new_body"})
            doc.recompute()
            volume = 0.0 if step.Shape.isNull() else step.Shape.Volume
            _print(areas == ["InternalFace1"] and abs(volume - 4000) < 0.1,
                   "whole on the Front plane, %s: %s, %.3f, expected 4000" % (label, areas, volume))
        except Exception as exc:
            _print(False, "whole on the Front plane, %s: %s" % (label, exc))
        App.closeDocument(doc.Name)


def says_where_open():
    """The refusal of a sketch without an area says where it is open."""
    from fission180 import extrude

    doc, _body, sketch = _new("open", poly((0, 0), (40, 0), (40, 20), (0, 20), (0, 0.5), close=False))
    try:
        extrude.build([(sketch, "")], {"distance": 5.0})
        _print(False, "an open outline is refused")
    except extrude.ExtrudeError as exc:
        _print("no closed area" in str(exc) and "open at (0, 0), (0, 0.5)." in str(exc),
               "an open outline is refused, with where it is open: %s" % exc)
    App.closeDocument(doc.Name)
    # two sides a hair too long: they cross there, so that corner is closed
    long = [e.toShape() for e in (line(0, 0, 40.0004, 0), line(40, -0.0004, 40, 20),
                                  line(40, 20, 0, 20), line(0, 20, 0, 0))]
    from fission180 import sketch_regions

    points = sketch_regions.open_ends(long)
    _print(len(sketch_regions.regions(long)) == 1 and not points,
           "sides a hair too long are one closed area, open nowhere (%s)" % points)


def outline_of_a_loft():
    """A lofted board's outline as Intersect draws it (replay_03_surfboard): two splines of 1000
    poles, their ends a millionth apart. Its loose ends took 9 s to look at, at every click."""
    import os

    import Part
    from fission180 import sketch_regions

    shape = Part.Shape()
    here = os.path.dirname(os.path.abspath(__file__))
    shape.importBrep(os.path.join(os.path.dirname(here), "fixtures", "board_outline.brep"))
    started = work_clock.start()
    made = sketch_regions.bridges(shape.Edges)
    took = work_clock.since(started)
    _print(len(made) == 1 and took < 4.0,
           "a lofted board's outline: its gap is closed, and quickly (%d, %.1f s)" % (len(made), took))
    # the lighter copy Extrude's start test cuts the parts with (one cut took 13 s)
    from fission180 import extrude_bodies

    edge = shape.Edges[0]
    chord = Part.LineSegment(edge.Vertexes[-1].Point, edge.Vertexes[0].Point).toShape()
    face = Part.Face(Part.Wire([edge, chord]))
    light = extrude_bodies._light_face(face)
    poles = max(getattr(e.Curve, "NbPoles", 0) for e in light.Edges)
    out = [p for p in light.OuterWire.discretize(97) if not face.isInside(p, 1e-6, True)]
    _print(poles < 400 and 0.95 * face.Area < light.Area < face.Area and not out,
           "Extrude's start test draws it lighter, just inside (%d poles, %.4f of the area)"
           % (poles, light.Area / face.Area))
    # (a half space that shares nothing with it, its side along the outline, and one with a half)
    box = face.BoundBox
    slab = light.extrude(V(0, 0, 0.01))
    for start, share in ((box.XMin - 50, 0.0), (box.Center.x - 50, None)):
        block = Part.makeBox(50, box.YLength + 20, 2, V(start, box.YMin - 10, -1))
        got = block.common(slab).Volume / slab.Volume
        want = block.common(face).Area / face.Area if share is None else share
        _print(abs(got - want) < 0.01, "...and its share in a body is right (%.3f, %.3f)" % (got, want))
    plain = Part.Face(Part.makePolygon([V(0, 0, 0), V(9, 0, 0), V(9, 9, 0), V(0, 0, 0)]))
    _print(extrude_bodies._light_face(plain) is plain, "a plain profile is taken as it is")


def main():
    from fission180 import sketch_area_fill

    sketch_area_fill.install()  # (as at start-up)
    for label, (geometry, want) in cases().items():
        try:
            check(label, geometry, want)
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (label, type(exc).__name__, exc))
    whole_sketches()
    sweep_and_loft()
    curves_added_later()
    whole_on_the_front_plane()
    says_where_open()
    outline_of_a_loft()
    print("profiles check done %d" % _count[0], flush=True)
