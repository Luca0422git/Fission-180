# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sketch > Offset of splines, ellipses and conics, alone and in chains with lines and arcs
(sketch_offset_free.py, sketch_offset_build.fitted). Real FreeCAD, no window; run by
Fission180Tests/unit/test_sketch_offset_smooth_freecad.py. Prints "smooth check BAD <what>" for
every failed check and "smooth check done <n>" at the end.

Every offset is measured against its original with OpenCASCADE: 200 points along each new curve
lie the distance away within 0.01 mm. A closed chain and its offset are padded between: the
area is one ring. The sketch stays solved, with nothing redundant.
"""

import math
import traceback

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
NEAR = 0.01  # mm, what the user was promised
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("smooth check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def line(x0, y0, x1, y1):
    return Part.LineSegment(V(x0, y0, 0), V(x1, y1, 0))


def spline(*points, closed=False):
    curve = Part.BSplineCurve()
    curve.interpolate([V(x, y, 0) for x, y in points], PeriodicFlag=closed)
    return curve


def poles(*points):
    curve = Part.BSplineCurve()
    curve.buildFromPoles([V(x, y, 0) for x, y in points], False, 3)
    return curve


def ellipse(a=20.0, b=10.0, turn=30.0, x=5.0, y=3.0):
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    center = V(x, y, 0)
    return Part.Ellipse(center + V(a * c, a * s, 0), center + V(-b * s, b * c, 0), center)


def half_ellipse():
    return Part.ArcOfEllipse(ellipse(20, 10, 0, 0, 0), 0.0, math.pi)


def tangent_slot():
    """A line, a spline that leaves it and meets the next one smoothly, that line."""
    curve = Part.BSplineCurve()
    curve.interpolate(Points=[V(30, 0, 0), V(42, 8, 0), V(30, 20, 0)], InitialTangent=V(1, 0, 0),
                      FinalTangent=V(-1, 0, 0))  # fmt: skip
    return [line(0, 0, 30, 0), curve, line(30, 20, 0, 20), line(0, 20, 0, 0)]


def parabola():
    curve = Part.Parabola()
    curve.Focal = 5.0
    return Part.ArcOfParabola(curve, -15.0, 15.0)


# name: (the curves of the sketch, the distances (+ the right, outside a closed chain))
CASES = {
    "an ellipse": ([ellipse()], (3.0, -3.0, 25.0, -4.9)),
    "a closed spline": ([spline((0, 0), (20, -5), (30, 10), (15, 25), (-5, 15), closed=True)],
                        (4.0, -4.0)),  # fmt: skip
    "an open spline": ([spline((0, 0), (10, 8), (20, 3), (30, 12))], (1.0, -1.0)),
    "a control point spline": ([poles((0, 0), (5, 20), (25, 20), (30, 0), (50, 5))], (3.0, -3.0)),
    "an arc of an ellipse": ([Part.ArcOfEllipse(ellipse(), 0.3, 2.5)], (2.0, -2.0)),
    "a parabola": ([parabola()], (2.0, -2.0)),
    "half an ellipse and a line": ([half_ellipse(), line(-20, 0, 20, 0)], (2.0, -2.0)),
    "a loop with a spline side": (
        [line(0, 0, 30, 0), line(30, 0, 30, 20), spline((30, 20), (20, 26), (10, 16), (0, 20)),
         line(0, 20, 0, 0)], (2.0, -2.0)),  # fmt: skip
    "a loop smooth on both sides": (tangent_slot(), (3.0, -3.0)),
    "a spline and an arc": (
        [spline((0, 0), (10, 6), (20, 0)),
         Part.ArcOfCircle(Part.Circle(V(10, 0, 0), V(0, 0, 1), 10), math.pi, 2 * math.pi)],
        (2.0, -2.0)),  # fmt: skip
    "two splines": (
        [spline((0, 0), (10, 10), (20, 0)), spline((20, 0), (12, -12), (0, 0))], (2.0, -2.0)),
    "an open chain": (
        [line(-20, 0, 0, 0), spline((0, 0), (10, 8), (20, 3)), line(20, 3, 40, 3)], (2.0, -2.0)),
}  # fmt: skip


def _made(sketch, d, keys=None):
    from fission180 import sketch_offset_build as build
    from fission180 import sketch_offset_core as core

    keys = keys if keys is not None else list(range(len(sketch.Geometry)))
    curves = {k: build.curve_of(sketch.Geometry[k]) for k in keys}
    found = core.chains(curves, order=keys)
    results = [(chain, core.offset(chain, curves, d)) for chain in found]
    return found, build.add_offset(sketch, found, curves, results, abs(d))


def _sketch(geometry):
    doc = App.newDocument("smooth")
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(list(geometry), False)
    doc.recompute()
    return doc, sketch


def _solved(sketch):
    return (sketch.solve() == 0 and not sketch.RedundantConstraints
            and not sketch.ConflictingConstraints)  # fmt: skip


def offsets(name, d):
    from fission180 import sketch_offset_core as core
    from fission180.sketch_offset_build import KINDS

    geometry, _all = CASES[name]
    doc, sketch = _sketch(geometry)
    n = len(geometry)
    _print(all(g.TypeId in KINDS for g in geometry), "%s: Offset takes it" % name)
    found, made = _made(sketch, d)
    new = [sketch.Geometry[i] for i in made["curves"]]
    old = Part.Compound([g.toShape() for g in geometry])
    ends = [v.Point for v in old.Vertexes]
    worst = 0.0
    for g in new:
        edge = g.toShape()
        for p in edge.discretize(Number=200):
            foot = old.distToShape(Part.Vertex(p))[1][0][0]
            if min((foot - e).Length for e in ends) > 1e-3 or found[0].closed and len(new) == 1:
                worst = max(worst, abs((p - foot).Length - abs(d)))
    # (what is nearest to a corner of the original is a corner's extension: further away)
    _print(worst < NEAR, "%s, %g: at most %.4f mm off the distance (%d curves, %s poles)"
           % (name, d, worst, len(new), [getattr(g, "NbPoles", "-") for g in new]))  # fmt: skip
    joined = Part.sortEdges([g.toShape() for g in new])
    _print(len(new) == n and len(joined) == 1 and _solved(sketch) and not made["dropped"],
           "%s, %g: one chain of %d, solved (%s)" % (name, d, len(new), made["dropped"]))  # fmt: skip
    doc.recompute()
    wire = Part.Wire(joined[0])
    _print(wire.isClosed() == found[0].closed and Part.Wire(joined[0]).isValid()
           and "Invalid" not in sketch.State, "%s, %g: closed like the original" % (name, d))  # fmt: skip
    if found[0].closed:
        inner, outer = Part.Face(Part.Wire(Part.sortEdges(old.Edges)[0])), Part.Face(wire)
        if d < 0:
            inner, outer = outer, inner
        ring = outer.cut(inner)
        _print(ring.isValid() and abs(ring.Area - (outer.Area - inner.Area)) < 0.1,
               "%s, %g: outside of it all round (%.4f, %.4f - %.4f)"
               % (name, d, ring.Area, outer.Area, inner.Area))  # fmt: skip
    _print(made["dimension"] is None and made["fixed"] == made["curves"],
           "%s, %g: fixed, no dimension" % (name, d))  # fmt: skip
    App.closeDocument(doc.Name)
    return core


def steiner():
    """An ellipse's offset by d outwards: area + perimeter d + pi d^2, exactly."""
    doc, sketch = _sketch([ellipse()])
    _found, made = _made(sketch, 7.0)
    first = sketch.Geometry[0].toShape()
    area = Part.Face(Part.Wire(sketch.Geometry[made["curves"][0]].toShape())).Area
    want = math.pi * 200 + 7.0 * first.Length + math.pi * 49
    _print(abs(area - want) < 0.15, "the ellipse 7 out: %.4f, expected %.4f" % (area, want))
    App.closeDocument(doc.Name)


def mixed():
    """A spline's chain and a square picked together: the square keeps its dimension."""
    square = [line(60, 0, 80, 0), line(80, 0, 80, 20), line(80, 20, 60, 20), line(60, 20, 60, 0)]
    doc, sketch = _sketch([ellipse()] + square)
    sketch.addConstraint([Sketcher.Constraint("Coincident", i, 2, 1 + i % 4, 1)
                          for i in range(1, 5)])  # fmt: skip
    sketch.addConstraint([Sketcher.Constraint("Horizontal", 1), Sketcher.Constraint("Vertical", 2),
                          Sketcher.Constraint("Horizontal", 3), Sketcher.Constraint("Vertical", 4)])
    _found, made = _made(sketch, 2.0)
    dimension = made["dimension"]
    _print(len(made["fixed"]) == 1 and dimension is not None and _solved(sketch),
           "an ellipse and a square: %s" % made)  # fmt: skip
    sketch.setDatum(dimension, App.Units.Quantity("5 mm"))
    outer = [sketch.Geometry[i] for i in made["curves"] if i not in made["fixed"]]
    boxes = [Part.Compound([g.toShape() for g in side]).BoundBox
             for side in (outer, sketch.Geometry[1:5])]  # fmt: skip
    more = [boxes[0].XLength - boxes[1].XLength, boxes[0].YLength - boxes[1].YLength]
    _print(max(abs(m - 10) for m in more) < 1e-6 and _solved(sketch),
           "the square's offset follows its dimension: %s" % more)  # fmt: skip
    App.closeDocument(doc.Name)


def refused():
    """Too far for a bend, a spline with a corner in it: said in plain words, nothing is made."""
    from fission180 import sketch_offset_core as core

    corner = Part.BSplineCurve()
    corner.buildFromPolesMultsKnots(
        [V(0, 0, 0), V(5, 5, 0), V(10, 0, 0), V(15, 5, 0), V(20, 0, 0)], [3, 2, 3], [0, 1, 2],
        False, 2)  # fmt: skip
    for what, geometry, d, word in (
        ("an ellipse 6 in", ellipse(), -6.0, "bends more tightly"),
        ("a spline past its bend", CASES["an open spline"][0][0], 60.0, "bends more tightly"),
        ("a spline with a corner", corner, 1.0, "sharp corner"),
    ):
        doc, sketch = _sketch([geometry])
        try:
            _made(sketch, d)
            _print(False, "%s was offset" % what)
        except core.OffsetError as exc:
            _print(word in str(exc) and len(sketch.Geometry) == 1, "%s: %s" % (what, exc))
        App.closeDocument(doc.Name)


def main():
    cases = [(offsets, (name, d)) for name in CASES for d in CASES[name][1]]
    cases += [(case, ()) for case in (steiner, mixed, refused)]
    for case, args in cases:
        try:
            case(*args)
        except Exception as exc:
            traceback.print_exc()
            _print(False, "%s %s raised %s: %s" % (case.__name__, args, type(exc).__name__, exc))
            for name in list(App.listDocuments()):
                App.closeDocument(name)
    print("smooth check done %d" % _count[0], flush=True)
